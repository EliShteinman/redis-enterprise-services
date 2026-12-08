import logging
from functools import partial

from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.planning.creation.active_active_steps import (
    ActiveActiveSteps,
    local_database_uid,
)
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.creation.database_to_create_on import database_to_create_on
from redis_enterprise_services.planning.keys import READ_DATABASE_STEP_KEY, lock_keys
from redis_enterprise_services.planning.site import Site, Sites
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.spec.database_spec import ActiveActiveSpec
from redis_enterprise_services.planning.user_resources import (
    UserResourceNaming,
    UserResources,
    resources_of_users,
)
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep, SagaPlan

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

    def plan(self, *, saga_id: str, sites: Sites, spec: ActiveActiveSpec) -> SagaPlan:
        steps: list[AnyPlannedStep] = self._planned_steps(saga_id=saga_id, sites=sites, spec=spec)
        fqdns: list[str] = [cluster.fqdn for cluster in sites.clusters]
        logger.info(msg=f"Active-Active database {spec.database.name} on {fqdns} plans {len(steps)} steps")
        return SagaPlan(
            steps=steps,
            lock_keys=lock_keys(
                clusters=sites.clusters,
                database_name=spec.database.name,
                user_names=[user.name for user in spec.users],
            ),
        )

    def _planned_steps(self, *, saga_id: str, sites: Sites, spec: ActiveActiveSpec) -> list[AnyPlannedStep]:
        coordinator: Site = sites.coordinator
        database: DatabaseToCreate = database_to_create_on(
            cluster=coordinator.cluster, database=spec.database
        )
        settings: CrdbCreationSettings = self._database_defaults.crdb_settings(
            cluster=coordinator.cluster, requested=spec.crdb
        )
        resources_of_users_by_site: list[tuple[Site, list[UserResources]]] = self._resources_of_users_by_site(
            sites=sites, spec=spec
        )
        return [
            self._active_active_steps.creation_step(
                saga_id=saga_id,
                coordinator=coordinator.address,
                members=sites.addresses,
                database=database,
                settings=settings,
            ),
            *(self._active_active_steps.local_instance_step(site=site) for site in sites.members),
            *self._user_steps(spec=spec, resources_of_users_by_site=resources_of_users_by_site),
            *self._active_active_steps.permissions_steps(
                saga_id=saga_id,
                coordinator=coordinator.address,
                resources_of_users_by_site=resources_of_users_by_site,
            ),
            *self._read_database_steps(resources_of_users_by_site=resources_of_users_by_site),
            self._active_active_steps.read_crdb_step(
                coordinator=coordinator.address, database=database, settings=settings
            ),
        ]

    def _resources_of_users_by_site(
        self, *, sites: Sites, spec: ActiveActiveSpec
    ) -> list[tuple[Site, list[UserResources]]]:
        return [
            (site, resources_of_users(resource_naming=self._resource_naming, spec=spec, keys=site.keys))
            for site in sites.members
        ]

    def _user_steps(
        self, *, spec: ActiveActiveSpec, resources_of_users_by_site: list[tuple[Site, list[UserResources]]]
    ) -> list[AnyPlannedStep]:
        return [
            step
            for site, users_resources in resources_of_users_by_site
            for user, resources in zip(spec.users, users_resources, strict=True)
            for step in self._steps.user_steps(
                address=site.address,
                user=user,
                resources=resources,
                database_uid_of=partial(local_database_uid, keys=site.keys),
            )
        ]

    def _read_database_steps(
        self, *, resources_of_users_by_site: list[tuple[Site, list[UserResources]]]
    ) -> list[AnyPlannedStep]:
        return [
            self._steps.read_database_step(
                key=site.keys.of(step_key=READ_DATABASE_STEP_KEY),
                address=site.address,
                database_uid_of=partial(local_database_uid, keys=site.keys),
                resources_of_users=users_resources,
            )
            for site, users_resources in resources_of_users_by_site
        ]
