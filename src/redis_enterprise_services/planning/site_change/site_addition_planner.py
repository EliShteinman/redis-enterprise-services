import logging
from functools import partial
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.steps.added_instance import AddedInstance
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.creation.active_active_steps import ActiveActiveSteps
from redis_enterprise_services.planning.creation.crdb_step_results import (
    local_database_uid,
    local_instance_of,
)
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.keys import (
    ADD_INSTANCE_STEP_KEY,
    LOCAL_DATABASE_STEP_KEY,
    PERMISSIONS_STEP_KEY,
    READ_DATABASE_STEP_KEY,
    READ_PERMISSIONS_STEP_KEY,
    crdb_task_id,
    lock_keys,
)
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.planning.role_permissions import (
    created_permission_fields,
)
from redis_enterprise_services.planning.site import Site, SiteKeys, Sites
from redis_enterprise_services.planning.site_change.site_reads import unchanged_site_reads
from redis_enterprise_services.planning.spec.database_spec import DatabaseUserSpec
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.step_inputs import fixed_input
from redis_enterprise_services.planning.update.permissions.permission_sources import CreatedPermission
from redis_enterprise_services.planning.update.permissions.permissions_steps import PermissionsSteps
from redis_enterprise_services.planning.update.permissions.single_site_permissions_planner import (
    locked_user_names,
)
from redis_enterprise_services.planning.user_resources import (
    UserResourceNaming,
    UserResources,
    resources_of_named_users,
)
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep, SagaPlan
from redis_enterprise_services.saga.plan.step_results import StepResults
from redis_enterprise_services.steps.crdb.add_crdb_instance import AddCrdbInstanceInput
from redis_enterprise_services.steps.crdb.find_local_crdb_instance import FindLocalCrdbInstanceInput
from redis_enterprise_services.steps.crdb.update_crdb_instances import UpdateCrdbInstancesInput

logger: logging.Logger = logging.getLogger(name=__name__)


class SiteAddition(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    sites: Sites
    new_site: Site
    tree: CrdbTree
    users: list[DatabaseUserSpec]


class SiteAdditionPlanner:
    def __init__(
        self,
        *,
        resource_naming: UserResourceNaming,
        add_instance: SagaStep[AddCrdbInstanceInput, AddedInstance],
        creation_steps: CreationSteps,
        active_active_steps: ActiveActiveSteps,
        permissions_steps: PermissionsSteps,
    ) -> None:
        self._resource_naming: UserResourceNaming = resource_naming
        self._add_instance: SagaStep[AddCrdbInstanceInput, AddedInstance] = add_instance
        self._creation_steps: CreationSteps = creation_steps
        self._active_active_steps: ActiveActiveSteps = active_active_steps
        self._permissions_steps: PermissionsSteps = permissions_steps

    def plan(self, *, saga_id: str, addition: SiteAddition) -> SagaPlan:
        steps: list[AnyPlannedStep] = self._planned_steps(saga_id=saga_id, addition=addition)
        logger.info(
            msg=f"adding {addition.new_site.cluster.fqdn} to Active-Active {addition.tree.name} plans "
            f"{len(steps)} steps"
        )
        return SagaPlan(steps=steps, lock_keys=addition_lock_keys(addition=addition))

    def _planned_steps(self, *, saga_id: str, addition: SiteAddition) -> list[AnyPlannedStep]:
        new_site: Site = addition.new_site
        tree: CrdbTree = addition.tree
        resources_of_users: list[UserResources] = self.users_resources(addition=addition)
        return [
            self._add_instance_step(saga_id=saga_id, addition=addition),
            self._local_database_step(new_site=new_site, tree=tree),
            *self._new_site_user_steps(new_site=new_site, users=addition.users, resources=resources_of_users),
            *self._new_instance_permissions_steps(
                saga_id=saga_id, addition=addition, resources=resources_of_users
            ),
            *self._unchanged_sites_reads(sites=addition.sites, tree=tree),
            *self._new_site_reads(new_site=new_site, users=addition.users, resources=resources_of_users),
            self._active_active_steps.existing_crdb_read_step(
                coordinator=addition.sites.coordinator.address, guid=tree.crdb_guid
            ),
        ]

    def planned_resources(self, *, addition: SiteAddition) -> list[PlannedResource]:
        return [
            added_instance_resource(new_site=addition.new_site, tree=addition.tree),
            *self._new_site_user_resources(addition=addition),
            *new_instance_permissions_resources(addition=addition),
        ]

    def users_resources(self, *, addition: SiteAddition) -> list[UserResources]:
        return resources_of_named_users(
            resource_naming=self._resource_naming,
            database_name=addition.tree.name,
            user_names=[user.name for user in addition.users],
            keys=addition.new_site.keys,
        )

    def _new_site_user_resources(self, *, addition: SiteAddition) -> list[PlannedResource]:
        return [
            PlannedResource(
                step_key=resource.step_key,
                cluster_url=addition.new_site.cluster.api_url,
                resource_type=resource.kind,
                name=resource.name,
                uid_step_key=resource.step_key,
            )
            for resources in self.users_resources(addition=addition)
            for resource in resources.in_creation_order
        ]

    def _add_instance_step(self, *, saga_id: str, addition: SiteAddition) -> AnyPlannedStep:
        return PlannedStep(
            key=ADD_INSTANCE_STEP_KEY,
            step=self._add_instance,
            build_input=partial(
                fixed_input,
                step_input=AddCrdbInstanceInput(
                    coordinator=addition.sites.coordinator.address,
                    member=addition.new_site.address,
                    guid=str(addition.tree.crdb_guid),
                    task_id=crdb_task_id(saga_id=saga_id, step_key=ADD_INSTANCE_STEP_KEY),
                ),
            ),
        )

    def _local_database_step(self, *, new_site: Site, tree: CrdbTree) -> AnyPlannedStep:
        return PlannedStep(
            key=new_site.keys.of(step_key=LOCAL_DATABASE_STEP_KEY),
            step=self._active_active_steps.find_local_instance,
            build_input=partial(
                fixed_input,
                step_input=FindLocalCrdbInstanceInput(cluster=new_site.address, guid=str(tree.crdb_guid)),
            ),
        )

    def _new_site_user_steps(
        self, *, new_site: Site, users: list[DatabaseUserSpec], resources: list[UserResources]
    ) -> list[AnyPlannedStep]:
        return [
            step
            for user, user_resources_on_site in zip(users, resources, strict=True)
            for step in self._creation_steps.user_steps(
                address=new_site.address,
                user=user,
                resources=user_resources_on_site,
                database_uid_of=partial(local_database_uid, keys=new_site.keys),
            )
        ]

    def _new_instance_permissions_steps(
        self, *, saga_id: str, addition: SiteAddition, resources: list[UserResources]
    ) -> list[AnyPlannedStep]:
        if not resources:
            return []
        return [
            PlannedStep(
                key=PERMISSIONS_STEP_KEY,
                step=self._active_active_steps.update_instances,
                build_input=partial(
                    new_instance_permissions_input,
                    coordinator=addition.sites.coordinator.address,
                    guid=str(addition.tree.crdb_guid),
                    keys=addition.new_site.keys,
                    resources_of_users=resources,
                    task_id=crdb_task_id(saga_id=saga_id, step_key=PERMISSIONS_STEP_KEY),
                ),
            )
        ]

    def _unchanged_sites_reads(self, *, sites: Sites, tree: CrdbTree) -> list[AnyPlannedStep]:
        return [
            step
            for placed in sites.placed(trees=tree.sites)
            for step in unchanged_site_reads(
                placed=placed,
                creation_steps=self._creation_steps,
                permissions_steps=self._permissions_steps,
            )
        ]

    def _new_site_reads(
        self, *, new_site: Site, users: list[DatabaseUserSpec], resources: list[UserResources]
    ) -> list[AnyPlannedStep]:
        return [
            self._creation_steps.read_database_step(
                key=new_site.keys.of(step_key=READ_DATABASE_STEP_KEY),
                address=new_site.address,
                database_uid_of=partial(local_database_uid, keys=new_site.keys),
                resources_of_users=resources,
            ),
            self._permissions_steps.read_permissions_step(
                key=new_site.keys.of(step_key=READ_PERMISSIONS_STEP_KEY),
                address=new_site.address,
                sources=[
                    CreatedPermission(resources=user_resources_on_site, acl_rule=user.acl_rule)
                    for user, user_resources_on_site in zip(users, resources, strict=True)
                ],
            ),
        ]


def added_instance_resource(*, new_site: Site, tree: CrdbTree) -> PlannedResource:
    return PlannedResource(
        step_key=ADD_INSTANCE_STEP_KEY,
        cluster_url=new_site.cluster.api_url,
        resource_type=ClusterResourceKind.DATABASE,
        name=tree.name,
        crdb_guid=tree.crdb_guid,
    )


def new_instance_permissions_resources(*, addition: SiteAddition) -> list[PlannedResource]:
    if not addition.users:
        return []
    return [
        PlannedResource(
            step_key=PERMISSIONS_STEP_KEY,
            cluster_url=addition.sites.coordinator.cluster.api_url,
            resource_type=ClusterResourceKind.PERMISSIONS,
            name=addition.tree.name,
            crdb_guid=addition.tree.crdb_guid,
        )
    ]


def addition_lock_keys(*, addition: SiteAddition) -> list[str]:
    tree: CrdbTree = addition.tree
    return lock_keys(
        clusters=[*addition.sites.clusters, addition.new_site.cluster],
        database_name=tree.name,
        user_names=locked_user_names(
            trees=[site_tree.database_tree(name=tree.name) for site_tree in tree.sites],
            user_names=[user.name for user in addition.users],
        ),
    )


def new_instance_permissions_input(
    *,
    step_results: StepResults,
    coordinator: ClusterAddress,
    guid: str,
    keys: SiteKeys,
    resources_of_users: list[UserResources],
    task_id: str,
) -> UpdateCrdbInstancesInput:
    values: DatabaseFields = created_permission_fields(
        step_results=step_results, resources_of_users=resources_of_users
    )
    return UpdateCrdbInstancesInput(
        coordinator=coordinator,
        guid=guid,
        values_by_instance={local_instance_of(step_results=step_results, keys=keys).instance_id: values},
        task_id=task_id,
    )
