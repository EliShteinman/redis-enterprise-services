import logging
from functools import partial
from typing import Any

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.config.state_settings import LockKeyTemplates
from redis_enterprise_services.configured_cluster import ConfiguredCluster
from redis_enterprise_services.enums.operation import ResourceType
from redis_enterprise_services.planning.creation_steps import fixed_input
from redis_enterprise_services.planning.keys import DELETE_DATABASE_STEP_KEY, delete_step_key, lock_keys
from redis_enterprise_services.planning.placement import address_of
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree
from redis_enterprise_services.resources.models import DeletedResource, DeleteResourceInput
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan

logger: logging.Logger = logging.getLogger(name=__name__)

type AnyPlannedStep = PlannedStep[Any, Any]
type DeleteStep = SagaStep[DeleteResourceInput, DeletedResource]


class PlannedDeletion(BaseModel):
    model_config = ConfigDict(frozen=True)

    step_key: str
    resource_type: ResourceType
    deletion: DeleteResourceInput


class SingleSiteDeletionPlanner:
    def __init__(
        self,
        *,
        delete_database: DeleteStep,
        delete_user: DeleteStep,
        delete_role: DeleteStep,
        delete_acl: DeleteStep,
        resource_naming: UserResourceNaming,
        lock_key_templates: LockKeyTemplates,
    ) -> None:
        self._step_by_type: dict[ResourceType, DeleteStep] = {
            ResourceType.DATABASE: delete_database,
            ResourceType.USER: delete_user,
            ResourceType.ROLE: delete_role,
            ResourceType.ACL: delete_acl,
        }
        self._resource_naming: UserResourceNaming = resource_naming
        self._lock_key_templates: LockKeyTemplates = lock_key_templates

    def plan(self, *, cluster: ConfiguredCluster, tree: DatabaseTree) -> SagaPlan:
        deletions: list[PlannedDeletion] = self.planned_deletions(cluster=cluster, tree=tree)
        logger.info(msg=f"deleting {tree.name} on {cluster.fqdn} plans {len(deletions)} steps")
        return SagaPlan(
            steps=[self.planned_step(planned=planned) for planned in deletions],
            lock_keys=lock_keys(
                templates=self._lock_key_templates,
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
        database: PlannedDeletion = planned(
            DELETE_DATABASE_STEP_KEY,
            ResourceType.DATABASE,
            address_of(cluster=cluster),
            tree.db_uid,
            tree.name,
        )
        return [database, *self.user_deletions(cluster=cluster, tree=tree)]

    def user_deletions(self, *, cluster: ConfiguredCluster, tree: DatabaseTree) -> list[PlannedDeletion]:
        address: ClusterAddress = address_of(cluster=cluster)
        deletions: list[PlannedDeletion] = []
        for user in tree.permissions:
            acl_name: str = self._resource_naming.acl_name(database_name=tree.name, user_name=user.user_name)
            deletions += [
                planned(
                    delete_step_key(resource_type="user", user_name=user.user_name),
                    ResourceType.USER,
                    address,
                    user.user_uid,
                    user.user_name,
                ),
                planned(
                    delete_step_key(resource_type="role", user_name=user.user_name),
                    ResourceType.ROLE,
                    address,
                    user.role_uid,
                    user.role_name,
                ),
                planned(
                    delete_step_key(resource_type="acl", user_name=user.user_name),
                    ResourceType.ACL,
                    address,
                    user.acl_uid,
                    acl_name,
                ),
            ]
        return deletions


def planned(
    step_key: str, resource_type: ResourceType, address: ClusterAddress, uid: int, name: str
) -> PlannedDeletion:
    return PlannedDeletion(
        step_key=step_key,
        resource_type=resource_type,
        deletion=DeleteResourceInput(cluster=address, uid=uid, name=name),
    )
