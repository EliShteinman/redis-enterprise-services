import logging
from functools import partial

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.creation.active_active_steps import (
    ActiveActiveSteps,
    AnyPlannedStep,
    local_database_uid,
)
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.creation.database_to_create_on import database_to_create_on
from redis_enterprise_services.planning.keys import READ_DATABASE_STEP_KEY, lock_keys, on_site
from redis_enterprise_services.planning.placement import address_of, coordinator_of
from redis_enterprise_services.planning.planned import UserResourceNaming, UserResources, site_user_resources
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.spec.database_spec import ActiveActiveSpec
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan

logger: logging.Logger = logging.getLogger(name=__name__)


class ActiveActiveCreationPlanner:
    def __init__(
        self,
        *,
        resource_naming: UserResourceNaming,
        database_defaults: DatabaseDefaults,
        steps: CreationSteps,
        active_active_steps: ActiveActiveSteps,
    ) -> None:
        self._resource_naming: UserResourceNaming = resource_naming
        self._database_defaults: DatabaseDefaults = database_defaults
        self._steps: CreationSteps = steps
        self._active_active_steps: ActiveActiveSteps = active_active_steps

    def plan(self, *, saga_id: str, clusters: list[ConfiguredCluster], spec: ActiveActiveSpec) -> SagaPlan:
        steps: list[AnyPlannedStep] = self._planned_steps(saga_id=saga_id, clusters=clusters, spec=spec)
        logger.info(
            msg=f"Active-Active database {spec.database.name} on {[cluster.fqdn for cluster in clusters]} "
            f"plans {len(steps)} steps"
        )
        return SagaPlan(
            steps=steps,
            lock_keys=lock_keys(
                clusters=clusters,
                database_name=spec.database.name,
                user_names=[user.name for user in spec.users],
            ),
        )

    def _planned_steps(
        self, *, saga_id: str, clusters: list[ConfiguredCluster], spec: ActiveActiveSpec
    ) -> list[AnyPlannedStep]:
        coordinator_cluster: ConfiguredCluster = coordinator_of(clusters=clusters)
        coordinator: ClusterAddress = address_of(cluster=coordinator_cluster)
        database: DatabaseToCreate = database_to_create_on(
            cluster=coordinator_cluster, database=spec.database
        )
        settings: CrdbCreationSettings = self._database_defaults.crdb_settings(
            cluster=coordinator_cluster, requested=spec.crdb
        )
        resources_of_users_by_fqdn: dict[str, list[UserResources]] = self._resources_of_users_by_fqdn(
            clusters=clusters, spec=spec
        )
        return [
            self._active_active_steps.creation_step(
                saga_id=saga_id,
                coordinator=coordinator,
                members=[address_of(cluster=cluster) for cluster in clusters],
                database=database,
                settings=settings,
            ),
            *(self._active_active_steps.local_instance_step(cluster=cluster) for cluster in clusters),
            *self._user_steps(
                clusters=clusters, spec=spec, resources_of_users_by_fqdn=resources_of_users_by_fqdn
            ),
            *self._active_active_steps.permissions_steps(
                saga_id=saga_id,
                coordinator=coordinator,
                resources_of_users_by_fqdn=resources_of_users_by_fqdn,
            ),
            *self._read_database_steps(
                clusters=clusters, resources_of_users_by_fqdn=resources_of_users_by_fqdn
            ),
            self._active_active_steps.read_crdb_step(
                coordinator=coordinator, database=database, settings=settings
            ),
        ]

    def _resources_of_users_by_fqdn(
        self, *, clusters: list[ConfiguredCluster], spec: ActiveActiveSpec
    ) -> dict[str, list[UserResources]]:
        return {
            cluster.fqdn: [
                site_user_resources(
                    resource_naming=self._resource_naming,
                    database_name=spec.database.name,
                    user_name=user.name,
                    cluster_fqdn=cluster.fqdn,
                )
                for user in spec.users
            ]
            for cluster in clusters
        }

    def _user_steps(
        self,
        *,
        clusters: list[ConfiguredCluster],
        spec: ActiveActiveSpec,
        resources_of_users_by_fqdn: dict[str, list[UserResources]],
    ) -> list[AnyPlannedStep]:
        return [
            step
            for cluster in clusters
            for user, resources in zip(spec.users, resources_of_users_by_fqdn[cluster.fqdn], strict=True)
            for step in self._steps.user_steps(
                address=address_of(cluster=cluster),
                user=user,
                resources=resources,
                database_uid_of=partial(local_database_uid, cluster_fqdn=cluster.fqdn),
            )
        ]

    def _read_database_steps(
        self, *, clusters: list[ConfiguredCluster], resources_of_users_by_fqdn: dict[str, list[UserResources]]
    ) -> list[AnyPlannedStep]:
        return [
            self._steps.read_database_step(
                key=on_site(cluster_fqdn=cluster.fqdn, step_key=READ_DATABASE_STEP_KEY),
                address=address_of(cluster=cluster),
                database_uid_of=partial(local_database_uid, cluster_fqdn=cluster.fqdn),
                resources_of_users=resources_of_users_by_fqdn[cluster.fqdn],
            )
            for cluster in clusters
        ]
