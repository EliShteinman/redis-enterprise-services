import logging
from functools import partial
from typing import Any

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.creation_steps import fixed_input
from redis_enterprise_services.planning.keys import DELETE_DATABASE_STEP_KEY, delete_step_key, lock_keys
from redis_enterprise_services.planning.placement import address_of
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.planned_resource import PlannedDeletion
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, UserTree
from redis_enterprise_services.resources.models import DeletedResource, DeleteResourceInput
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan

logger: logging.Logger = logging.getLogger(name=__name__)

type AnyPlannedStep = PlannedStep[Any, Any]
type DeleteStep = SagaStep[DeleteResourceInput, DeletedResource]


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
        database_deletion: PlannedDeletion = planned_deletion(
            step_key=DELETE_DATABASE_STEP_KEY,
            resource_type=ClusterResourceKind.DATABASE,
            address=address_of(cluster=cluster),
            uid=tree.db_uid,
            name=tree.name,
        )
        return [database_deletion, *self.user_deletions(cluster=cluster, tree=tree)]

    def user_deletions(self, *, cluster: ConfiguredCluster, tree: DatabaseTree) -> list[PlannedDeletion]:
        address: ClusterAddress = address_of(cluster=cluster)
        return [
            deletion
            for user in tree.permissions
            for deletion in self._deletions_of_user(address=address, database_name=tree.name, user=user)
        ]

    def _deletions_of_user(
        self, *, address: ClusterAddress, database_name: str, user: UserTree
    ) -> list[PlannedDeletion]:
        acl_name: str = self._resource_naming.acl_name(database_name=database_name, user_name=user.user_name)
        return [
            user_resource_deletion(
                address=address,
                user_name=user.user_name,
                resource_type=ClusterResourceKind.USER,
                uid=user.user_uid,
                name=user.user_name,
            ),
            user_resource_deletion(
                address=address,
                user_name=user.user_name,
                resource_type=ClusterResourceKind.ROLE,
                uid=user.role_uid,
                name=user.role_name,
            ),
            user_resource_deletion(
                address=address,
                user_name=user.user_name,
                resource_type=ClusterResourceKind.ACL,
                uid=user.acl_uid,
                name=acl_name,
            ),
        ]


def user_resource_deletion(
    *, address: ClusterAddress, user_name: str, resource_type: ClusterResourceKind, uid: int, name: str
) -> PlannedDeletion:
    return planned_deletion(
        step_key=delete_step_key(resource_type=resource_type, user_name=user_name),
        resource_type=resource_type,
        address=address,
        uid=uid,
        name=name,
    )


def planned_deletion(
    *, step_key: str, resource_type: ClusterResourceKind, address: ClusterAddress, uid: int, name: str
) -> PlannedDeletion:
    return PlannedDeletion(
        step_key=step_key,
        resource_type=resource_type,
        deletion=DeleteResourceInput(cluster=address, uid=uid, name=name),
    )
