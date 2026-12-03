import logging
from functools import partial
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.keys import DELETE_DATABASE_STEP_KEY, delete_step_key, lock_keys
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.planning.site import Site
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree
from redis_enterprise_services.planning.step_inputs import fixed_input
from redis_enterprise_services.resources.models import DeletedResource, DeleteResourceInput
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep, SagaPlan

logger: logging.Logger = logging.getLogger(name=__name__)

type DeleteStep = SagaStep[DeleteResourceInput, DeletedResource]


class PlannedDeletion(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    step_key: str
    resource_type: ClusterResourceKind
    deletion: DeleteResourceInput

    def planned_resource(self) -> PlannedResource:
        return PlannedResource(
            step_key=self.step_key,
            cluster_url=self.deletion.cluster.api_url,
            resource_type=self.resource_type,
            name=self.deletion.name,
            uid=self.deletion.uid,
        )


class SingleSiteDeletionPlanner:
    def __init__(
        self,
        *,
        delete_database: DeleteStep,
        delete_user: DeleteStep,
        delete_role: DeleteStep,
        delete_acl: DeleteStep,
        resource_naming: UserResourceNaming,
    ) -> None:
        self._step_by_type: dict[ClusterResourceKind, DeleteStep] = {
            ClusterResourceKind.DATABASE: delete_database,
            ClusterResourceKind.USER: delete_user,
            ClusterResourceKind.ROLE: delete_role,
            ClusterResourceKind.ACL: delete_acl,
        }
        self._resource_naming: UserResourceNaming = resource_naming

    def plan(self, *, cluster: ConfiguredCluster, tree: DatabaseTree) -> SagaPlan:
        deletions: list[PlannedDeletion] = self.planned_deletions(cluster=cluster, tree=tree)
        logger.info(msg=f"deleting {tree.name} on {cluster.fqdn} plans {len(deletions)} steps")
        return SagaPlan(
            steps=[self.planned_step(planned=planned) for planned in deletions],
            lock_keys=lock_keys(
                clusters=[cluster],
                database_name=tree.name,
                user_names=[user.user_name for user in tree.permissions],
            ),
        )

    def planned_step(self, *, planned: PlannedDeletion) -> AnyPlannedStep:
        return PlannedStep(
            key=planned.step_key,
            step=self._step_by_type[planned.resource_type],
            build_input=partial(fixed_input, step_input=planned.deletion),
        )

    def planned_deletions(self, *, cluster: ConfiguredCluster, tree: DatabaseTree) -> list[PlannedDeletion]:
        site: Site = Site.alone(cluster=cluster)
        database: PlannedDeletion = planned(
            step_key=DELETE_DATABASE_STEP_KEY,
            resource_type=ClusterResourceKind.DATABASE,
            address=site.address,
            uid=tree.db_uid,
            name=tree.name,
        )
        return [database, *self.user_deletions(site=site, tree=tree)]

    def user_deletions(self, *, site: Site, tree: DatabaseTree) -> list[PlannedDeletion]:
        deletions: list[PlannedDeletion] = []
        for user in tree.permissions:
            acl_name: str = self._resource_naming.acl_name(database_name=tree.name, user_name=user.user_name)
            for resource_type, uid, name in (
                (ClusterResourceKind.USER, user.user_uid, user.user_name),
                (ClusterResourceKind.ROLE, user.role_uid, user.role_name),
                (ClusterResourceKind.ACL, user.acl_uid, acl_name),
            ):
                deletions.append(
                    planned(
                        step_key=site.keys.of(
                            step_key=delete_step_key(resource_type=resource_type, user_name=user.user_name)
                        ),
                        resource_type=resource_type,
                        address=site.address,
                        uid=uid,
                        name=name,
                    )
                )
        return deletions


def planned_resources_of(*, deletions: list[PlannedDeletion]) -> list[PlannedResource]:
    return [deletion.planned_resource() for deletion in deletions]


def planned(
    *, step_key: str, resource_type: ClusterResourceKind, address: ClusterAddress, uid: int, name: str
) -> PlannedDeletion:
    return PlannedDeletion(
        step_key=step_key,
        resource_type=resource_type,
        deletion=DeleteResourceInput(cluster=address, uid=uid, name=name),
    )
