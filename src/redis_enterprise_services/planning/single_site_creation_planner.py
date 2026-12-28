import logging

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.creation_steps import (
    CreationSteps,
    created_database_uid,
)
from redis_enterprise_services.planning.keys import READ_DATABASE_STEP_KEY, lock_keys
from redis_enterprise_services.planning.planned import UserResourceNaming, UserResources, resources_of_users
from redis_enterprise_services.planning.site import Site
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep, SagaPlan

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

    def plan(self, *, site: Site, spec: DatabaseSpec) -> SagaPlan:
        steps: list[AnyPlannedStep] = self._planned_steps(site=site, spec=spec)
        logger.info(msg=f"database {spec.database.name} on {site.cluster.fqdn} plans {len(steps)} steps")
        return SagaPlan(
            steps=steps,
            lock_keys=lock_keys(
                clusters=[site.cluster],
                database_name=spec.database.name,
                user_names=[user.name for user in spec.users],
            ),
        )

    def _planned_steps(self, *, site: Site, spec: DatabaseSpec) -> list[AnyPlannedStep]:
        address: ClusterAddress = site.address
        users_resources: list[UserResources] = resources_of_users(
            resource_naming=self._resource_naming, spec=spec, keys=site.keys
        )
        return [
            self._steps.database_step(
                address=address, database=database_to_create(cluster=site.cluster, database=spec.database)
            ),
            *self._users_steps(address=address, spec=spec, users_resources=users_resources),
            *self._steps.permissions_steps(
                address=address, database_uid_of=created_database_uid, resources_of_users=users_resources
            ),
            self._steps.read_database_step(
                key=READ_DATABASE_STEP_KEY,
                address=address,
                database_uid_of=created_database_uid,
                resources_of_users=users_resources,
            ),
        ]

    def _users_steps(
        self, *, address: ClusterAddress, spec: DatabaseSpec, users_resources: list[UserResources]
    ) -> list[AnyPlannedStep]:
        return [
            step
            for user, resources in zip(spec.users, users_resources, strict=True)
            for step in self._steps.user_steps(
                address=address, user=user, resources=resources, database_uid_of=created_database_uid
            )
        ]


def database_to_create(*, cluster: ConfiguredCluster, database: NewDatabase) -> DatabaseToCreate:
    return DatabaseToCreate(
        **database.model_dump(), default_user_password=cluster.default_user_password.get_secret_value()
    )
