import logging

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.creation_steps import (
    AnyPlannedStep,
    CreationSteps,
    created_database_uid,
)
from redis_enterprise_services.planning.keys import READ_DATABASE_STEP_KEY, lock_keys
from redis_enterprise_services.planning.placement import address_of
from redis_enterprise_services.planning.planned import UserResourceNaming, UserResources, user_resources
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan

logger: logging.Logger = logging.getLogger(name=__name__)


class SingleSiteCreationPlanner:
    def __init__(
        self,
        *,
        resource_naming: UserResourceNaming,
        steps: CreationSteps,
    ) -> None:
        self._resource_naming: UserResourceNaming = resource_naming
        self._steps: CreationSteps = steps

    def plan(self, *, cluster: ConfiguredCluster, spec: DatabaseSpec) -> SagaPlan:
        steps: list[AnyPlannedStep] = self._planned_steps(cluster=cluster, spec=spec)
        logger.info(msg=f"database {spec.database.name} on {cluster.fqdn} plans {len(steps)} steps")
        return SagaPlan(
            steps=steps,
            lock_keys=lock_keys(
                clusters=[cluster],
                database_name=spec.database.name,
                user_names=[user.name for user in spec.users],
            ),
        )

    def _planned_steps(self, *, cluster: ConfiguredCluster, spec: DatabaseSpec) -> list[AnyPlannedStep]:
        address: ClusterAddress = address_of(cluster=cluster)
        resources_of_users: list[UserResources] = self._resources_of_users(spec=spec)
        return [
            self._steps.database_step(
                address=address, database=database_to_create(cluster=cluster, database=spec.database)
            ),
            *self._users_steps(address=address, spec=spec, resources_of_users=resources_of_users),
            *self._steps.permissions_steps(
                address=address, database_uid_of=created_database_uid, resources_of_users=resources_of_users
            ),
            self._steps.read_database_step(
                key=READ_DATABASE_STEP_KEY,
                address=address,
                database_uid_of=created_database_uid,
                resources_of_users=resources_of_users,
            ),
        ]

    def _resources_of_users(self, *, spec: DatabaseSpec) -> list[UserResources]:
        return [
            user_resources(
                resource_naming=self._resource_naming, database_name=spec.database.name, user_name=user.name
            )
            for user in spec.users
        ]

    def _users_steps(
        self, *, address: ClusterAddress, spec: DatabaseSpec, resources_of_users: list[UserResources]
    ) -> list[AnyPlannedStep]:
        return [
            step
            for user, resources in zip(spec.users, resources_of_users, strict=True)
            for step in self._steps.user_steps(
                address=address, user=user, resources=resources, database_uid_of=created_database_uid
            )
        ]


def database_to_create(*, cluster: ConfiguredCluster, database: NewDatabase) -> DatabaseToCreate:
    return DatabaseToCreate(
        **database.model_dump(), default_user_password=cluster.default_user_password.get_secret_value()
    )
