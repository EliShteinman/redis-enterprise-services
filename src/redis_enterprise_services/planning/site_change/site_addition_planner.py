import logging
from functools import partial

from pydantic import JsonValue

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.creation.active_active_steps import (
    ActiveActiveSteps,
    local_database_uid,
    local_instance_of,
)
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.keys import (
    ADD_INSTANCE_STEP_KEY,
    LOCAL_DATABASE_STEP_KEY,
    PERMISSIONS_STEP_KEY,
    READ_CRDB_STEP_KEY,
    READ_DATABASE_STEP_KEY,
    READ_PERMISSIONS_STEP_KEY,
    crdb_task_id,
    lock_keys,
)
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.planning.role_permissions import (
    created_role_permissions,
    roles_permissions_values,
)
from redis_enterprise_services.planning.site import Site, SiteKeys, Sites
from redis_enterprise_services.planning.site_change.site_reads import unchanged_site_reads
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.spec.database_spec import DatabaseUserSpec
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.step_inputs import fixed_input
from redis_enterprise_services.planning.update.permissions_steps import CreatedPermission, PermissionsSteps
from redis_enterprise_services.planning.user_resources import (
    UserResourceNaming,
    UserResources,
    user_resources,
)
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep, SagaPlan
from redis_enterprise_services.saga.plan.step_results import StepResults
from redis_enterprise_services.steps.crdb.add_crdb_instance import AddCrdbInstanceInput, AddedInstance
from redis_enterprise_services.steps.crdb.find_local_crdb_instance import FindLocalCrdbInstanceInput
from redis_enterprise_services.steps.crdb.read_crdb import ReadCrdbInput
from redis_enterprise_services.steps.crdb.update_crdb_instances import UpdateCrdbInstancesInput

logger: logging.Logger = logging.getLogger(name=__name__)


class SiteAdditionPlanner:
    def __init__(
        self,
        *,
        resource_naming: UserResourceNaming,
        database_defaults: DatabaseDefaults,
        add_instance: SagaStep[AddCrdbInstanceInput, AddedInstance],
        creation_steps: CreationSteps,
        active_active_steps: ActiveActiveSteps,
        permissions_steps: PermissionsSteps,
    ) -> None:
        self._resource_naming: UserResourceNaming = resource_naming
        self._database_defaults: DatabaseDefaults = database_defaults
        self._add_instance: SagaStep[AddCrdbInstanceInput, AddedInstance] = add_instance
        self._creation_steps: CreationSteps = creation_steps
        self._active_active_steps: ActiveActiveSteps = active_active_steps
        self._permissions_steps: PermissionsSteps = permissions_steps

    def plan(
        self, *, saga_id: str, sites: Sites, new_site: Site, tree: CrdbTree, users: list[DatabaseUserSpec]
    ) -> SagaPlan:
        resources: list[UserResources] = self.users_resources(new_site=new_site, tree=tree, users=users)
        steps: list[AnyPlannedStep] = [
            self._add_instance_step(saga_id=saga_id, sites=sites, new_site=new_site, tree=tree),
            self._local_database_step(new_site=new_site, tree=tree),
            *(
                step
                for user, user_resources_on_site in zip(users, resources, strict=True)
                for step in self._creation_steps.user_steps(
                    address=new_site.address,
                    user=user,
                    resources=user_resources_on_site,
                    database_uid=partial(local_database_uid, keys=new_site.keys),
                )
            ),
            *self._permissions_step(
                saga_id=saga_id,
                coordinator=sites.coordinator,
                new_site=new_site,
                tree=tree,
                resources=resources,
            ),
            *(
                step
                for placed in sites.placed(trees=tree.sites)
                for step in unchanged_site_reads(
                    placed=placed,
                    creation_steps=self._creation_steps,
                    permissions_steps=self._permissions_steps,
                )
            ),
            *self._new_site_reads(new_site=new_site, users=users, resources=resources),
            self._read_crdb_step(coordinator=sites.coordinator, tree=tree),
        ]
        logger.info(
            msg=f"adding {new_site.cluster.fqdn} to Active-Active {tree.name} plans {len(steps)} steps"
        )
        return SagaPlan(
            steps=steps,
            lock_keys=lock_keys(
                clusters=[*sites.clusters, new_site.cluster],
                database_name=tree.name,
                user_names=list(
                    dict.fromkeys(
                        [
                            *(user.user_name for site_tree in tree.sites for user in site_tree.permissions),
                            *(user.name for user in users),
                        ]
                    )
                ),
            ),
        )

    def planned_resources(
        self, *, sites: Sites, new_site: Site, tree: CrdbTree, users: list[DatabaseUserSpec]
    ) -> list[PlannedResource]:
        planned: list[PlannedResource] = [
            PlannedResource(
                step_key=ADD_INSTANCE_STEP_KEY,
                cluster_url=new_site.cluster.api_url,
                resource_type=ClusterResourceKind.DATABASE,
                name=tree.name,
                crdb_guid=tree.crdb_guid,
            ),
            *(
                PlannedResource(
                    step_key=resource.step_key,
                    cluster_url=new_site.cluster.api_url,
                    resource_type=resource.kind,
                    name=resource.name,
                    uid_step_key=resource.step_key,
                )
                for resources in self.users_resources(new_site=new_site, tree=tree, users=users)
                for resource in resources.in_creation_order()
            ),
        ]
        if users:
            planned.append(
                PlannedResource(
                    step_key=PERMISSIONS_STEP_KEY,
                    cluster_url=sites.coordinator.cluster.api_url,
                    resource_type=ClusterResourceKind.PERMISSIONS,
                    name=tree.name,
                    crdb_guid=tree.crdb_guid,
                )
            )
        return planned

    def users_resources(
        self, *, new_site: Site, tree: CrdbTree, users: list[DatabaseUserSpec]
    ) -> list[UserResources]:
        return [
            user_resources(
                naming=self._resource_naming, database_name=tree.name, user_name=user.name, keys=new_site.keys
            )
            for user in users
        ]

    def _add_instance_step(
        self, *, saga_id: str, sites: Sites, new_site: Site, tree: CrdbTree
    ) -> AnyPlannedStep:
        return PlannedStep(
            key=ADD_INSTANCE_STEP_KEY,
            step=self._add_instance,
            build_input=partial(
                fixed_input,
                step_input=AddCrdbInstanceInput(
                    coordinator=sites.coordinator.address,
                    member=new_site.address,
                    guid=str(tree.crdb_guid),
                    compression=self._database_defaults.crdb_settings(
                        cluster=sites.coordinator.cluster, requested=None
                    ).compression,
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

    def _permissions_step(
        self,
        *,
        saga_id: str,
        coordinator: Site,
        new_site: Site,
        tree: CrdbTree,
        resources: list[UserResources],
    ) -> list[AnyPlannedStep]:
        if not resources:
            return []
        return [
            PlannedStep(
                key=PERMISSIONS_STEP_KEY,
                step=self._active_active_steps.update_instances,
                build_input=partial(
                    new_instance_permissions_input,
                    coordinator=coordinator.address,
                    guid=str(tree.crdb_guid),
                    keys=new_site.keys,
                    resources_of_users=resources,
                    task_id=crdb_task_id(saga_id=saga_id, step_key=PERMISSIONS_STEP_KEY),
                ),
            )
        ]

    def _new_site_reads(
        self, *, new_site: Site, users: list[DatabaseUserSpec], resources: list[UserResources]
    ) -> list[AnyPlannedStep]:
        return [
            self._creation_steps.read_database_step(
                key=new_site.keys.of(step_key=READ_DATABASE_STEP_KEY),
                address=new_site.address,
                database_uid=partial(local_database_uid, keys=new_site.keys),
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

    def _read_crdb_step(self, *, coordinator: Site, tree: CrdbTree) -> AnyPlannedStep:
        return PlannedStep(
            key=READ_CRDB_STEP_KEY,
            step=self._active_active_steps.read_crdb,
            build_input=partial(
                fixed_input,
                step_input=ReadCrdbInput(coordinator=coordinator.address, guid=str(tree.crdb_guid)),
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
    values: dict[str, JsonValue] = roles_permissions_values(
        role_permissions=created_role_permissions(
            step_results=step_results, resources_of_users=resources_of_users
        )
    )
    return UpdateCrdbInstancesInput(
        coordinator=coordinator,
        guid=guid,
        values_by_instance={local_instance_of(step_results=step_results, keys=keys).instance_id: values},
        task_id=task_id,
    )
