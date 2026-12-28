import logging
from functools import partial

from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.creation.active_active_inputs import CrdbToCreate
from redis_enterprise_services.planning.creation.active_active_steps import ActiveActiveSteps
from redis_enterprise_services.planning.creation.crdb_step_results import local_database_uid
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.creation.database_to_create_on import database_to_create_on
from redis_enterprise_services.planning.keys import READ_DATABASE_STEP_KEY, lock_keys
from redis_enterprise_services.planning.site import Sites
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.spec.database_spec import ActiveActiveSpec
from redis_enterprise_services.planning.user_resources import (
    SiteUserResources,
    UserResourceNaming,
    user_resources_on_every_site,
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
        crdb: CrdbToCreate = self._crdb_to_create(saga_id=saga_id, sites=sites, spec=spec)
        resources_by_site: list[SiteUserResources] = user_resources_on_every_site(
            resource_naming=self._resource_naming, spec=spec, sites=sites
        )
        return [
            self._active_active_steps.creation_step(crdb=crdb),
            *(self._active_active_steps.local_instance_step(site=site) for site in sites.members),
            *self._user_steps(spec=spec, resources_by_site=resources_by_site),
            *self._active_active_steps.permissions_steps(crdb=crdb, resources_by_site=resources_by_site),
            *self._read_database_steps(resources_by_site=resources_by_site),
            self._active_active_steps.read_crdb_step(crdb=crdb),
        ]

    def _crdb_to_create(self, *, saga_id: str, sites: Sites, spec: ActiveActiveSpec) -> CrdbToCreate:
        coordinator: ConfiguredCluster = sites.coordinator.cluster
        return CrdbToCreate(
            saga_id=saga_id,
            sites=sites,
            database=database_to_create_on(cluster=coordinator, database=spec.database),
            settings=self._database_defaults.crdb_settings(cluster=coordinator, requested=spec.crdb),
        )

    def _user_steps(
        self, *, spec: ActiveActiveSpec, resources_by_site: list[SiteUserResources]
    ) -> list[AnyPlannedStep]:
        return [
            step
            for on_site in resources_by_site
            for user, resources in zip(spec.users, on_site.resources_of_users, strict=True)
            for step in self._steps.user_steps(
                address=on_site.site.address,
                user=user,
                resources=resources,
                database_uid_of=partial(local_database_uid, keys=on_site.site.keys),
            )
        ]

    def _read_database_steps(self, *, resources_by_site: list[SiteUserResources]) -> list[AnyPlannedStep]:
        return [
            self._steps.read_database_step(
                key=on_site.site.keys.of(step_key=READ_DATABASE_STEP_KEY),
                address=on_site.site.address,
                database_uid_of=partial(local_database_uid, keys=on_site.site.keys),
                resources_of_users=on_site.resources_of_users,
            )
            for on_site in resources_by_site
        ]
