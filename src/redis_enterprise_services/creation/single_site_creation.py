import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.remaining_resources import remaining_not_rolled_back
from redis_enterprise_services.creation.creation_result import (
    created_database_result,
    succeeded_creation,
)
from redis_enterprise_services.creation.requests.create_database_request import CreateDatabaseRequest
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.database_result import DatabaseResult
from redis_enterprise_services.planning.creation.name_availability import NameAvailability, requested_names
from redis_enterprise_services.planning.creation.planned_creation import planned_single_site_creation
from redis_enterprise_services.planning.creation.request_rules import SpecRules
from redis_enterprise_services.planning.creation.single_site_creation_planner import SingleSiteCreationPlanner
from redis_enterprise_services.planning.placement import resolve_cluster
from redis_enterprise_services.planning.site import Site
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec
from redis_enterprise_services.planning.user_resources import (
    UserResourceNaming,
)
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan

logger: logging.Logger = logging.getLogger(name=__name__)


class PreparedCreation(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    site: Site
    spec: DatabaseSpec


class SingleSiteCreation:
    def __init__(
        self,
        *,
        spec_rules: SpecRules,
        resource_naming: UserResourceNaming,
        clusters: list[ConfiguredCluster],
        database_defaults: DatabaseDefaults,
        name_availability: NameAvailability,
        planner: SingleSiteCreationPlanner,
    ) -> None:
        self._spec_rules: SpecRules = spec_rules
        self._resource_naming: UserResourceNaming = resource_naming
        self._clusters: list[ConfiguredCluster] = clusters
        self._database_defaults: DatabaseDefaults = database_defaults
        self._name_availability: NameAvailability = name_availability
        self._planner: SingleSiteCreationPlanner = planner

    def prepare(self, *, request: CreateDatabaseRequest) -> PreparedCreation:
        requested_database: NewDatabase = request.spec.database
        self._spec_rules.ensure_valid(spec=request.spec)
        cluster: ConfiguredCluster = resolve_cluster(clusters=self._clusters, placement=request.target.site)
        filled_database: NewDatabase = self._database_defaults.fill_in(
            cluster=cluster, requested=requested_database, kind=DatabaseKind.SINGLE_SITE
        )
        logger.info(msg=f"creating {filled_database.name} on {cluster.fqdn} is prepared")
        return PreparedCreation(
            site=Site.alone(cluster=cluster), spec=request.spec.with_database(database=filled_database)
        )

    def task_name(self, *, prepared: PreparedCreation) -> str:
        return f"creating {prepared.spec.database.name}"

    def plan(self, *, trace_id: str, prepared: PreparedCreation) -> SagaPlan:
        return self._planner.plan(site=prepared.site, spec=prepared.spec)

    def check_before_start(self, *, prepared: PreparedCreation) -> None:
        self._name_availability.ensure_free(
            clusters=[prepared.site.cluster],
            requested_names=requested_names(spec=prepared.spec, resource_naming=self._resource_naming),
        )

    def fallback_cluster_url(self, *, prepared: PreparedCreation) -> str:
        return prepared.site.cluster.api_url

    def succeeded_operation(
        self, *, trace_id: str, prepared: PreparedCreation, record: SagaRecord
    ) -> Operation:
        return succeeded_creation(
            trace_id=trace_id, database=self._database_result(prepared=prepared, record=record)
        )

    def _database_result(self, *, prepared: PreparedCreation, record: SagaRecord) -> DatabaseResult:
        return created_database_result(
            site=prepared.site,
            spec=prepared.spec,
            record=record,
            resource_naming=self._resource_naming,
        )

    def remaining_resources(
        self, *, prepared: PreparedCreation, record: SagaRecord
    ) -> list[RemainingResource]:
        return remaining_not_rolled_back(
            planned=planned_single_site_creation(
                spec=prepared.spec, resource_naming=self._resource_naming, site=prepared.site
            ),
            record=record,
        )

    def database_after_failure(self, *, prepared: PreparedCreation, record: SagaRecord) -> None:
        return None

    def cluster_of_step(self, *, prepared: PreparedCreation, step_key: str) -> ConfiguredCluster:
        return prepared.site.cluster


type SingleSiteDatabaseCreation = CommandStarter[CreateDatabaseRequest, PreparedCreation]
