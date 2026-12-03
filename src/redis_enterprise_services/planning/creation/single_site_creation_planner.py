import logging

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.creation.creation_steps import (
    CreationSteps,
    created_database_uid,
)
from redis_enterprise_services.planning.creation.database_to_create_on import database_to_create_on
from redis_enterprise_services.planning.keys import READ_DATABASE_STEP_KEY, lock_keys
from redis_enterprise_services.planning.planned import UserResourceNaming, UserResources, user_resources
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
        site: Site = Site.alone(cluster=cluster)
        address: ClusterAddress = site.address
        resources_of_users: list[UserResources] = [
            user_resources(
                naming=self._resource_naming,
                database_name=spec.database.name,
                user_name=user.name,
                keys=site.keys,
            )
            for user in spec.users
        ]
        return [
            self._steps.database_step(
                address=address, database=database_to_create_on(cluster=cluster, database=spec.database)
            ),
            *(
                step
                for user, resources in zip(spec.users, resources_of_users, strict=True)
                for step in self._steps.user_steps(
                    address=address, user=user, resources=resources, database_uid=created_database_uid
                )
            ),
            *self._steps.permissions_steps(
                address=address, database_uid=created_database_uid, resources_of_users=resources_of_users
            ),
            self._steps.read_database_step(
                key=READ_DATABASE_STEP_KEY,
                address=address,
                database_uid=created_database_uid,
                resources_of_users=resources_of_users,
            ),
        ]
