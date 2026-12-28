import logging

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.planning.creation.creation_inputs import created_database_uid
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.creation.database_to_create_on import database_to_create_on
from redis_enterprise_services.planning.keys import READ_DATABASE_STEP_KEY, lock_keys
from redis_enterprise_services.planning.site import Site
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec
from redis_enterprise_services.planning.user_resources import (
    UserResourceNaming,
    UserResources,
    resources_of_users,
)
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

    def _database_step(self, *, site: Site, spec: DatabaseSpec) -> AnyPlannedStep:
        return self._steps.database_step(
            address=site.address,
            database=database_to_create_on(cluster=site.cluster, database=spec.database),
        )

    def _planned_steps(self, *, site: Site, spec: DatabaseSpec) -> list[AnyPlannedStep]:
        users_resources: list[UserResources] = resources_of_users(
            resource_naming=self._resource_naming, spec=spec, keys=site.keys
        )
        return [
            self._database_step(site=site, spec=spec),
            *self._users_steps(address=site.address, spec=spec, users_resources=users_resources),
            *self._steps.permissions_steps(
                address=site.address, database_uid_of=created_database_uid, resources_of_users=users_resources
            ),
            self._steps.read_database_step(
                key=READ_DATABASE_STEP_KEY,
                address=site.address,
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
