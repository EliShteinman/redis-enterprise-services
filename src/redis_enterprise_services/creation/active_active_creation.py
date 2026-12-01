import logging
from collections.abc import Sequence
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.config.redis_api.redis_api_settings import ClusterApiSettings, DatabaseSettings
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.creation.creation_result import (
    created_active_active_result,
    remaining_resources,
    succeeded_creation,
)
from redis_enterprise_services.creation.requests.create_crdb_request import CreateCrdbRequest
from redis_enterprise_services.databases.new_database import PERSISTENCE_MODE_BY_FIELD, NewDatabase
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.exceptions.planning import DuplicateSitesError, MixedNetworksError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveDatabaseResult,
)
from redis_enterprise_services.planning.creation.active_active_creation_planner import (
    ActiveActiveCreationPlanner,
)
from redis_enterprise_services.planning.creation.name_availability import NameAvailability, requested_names
from redis_enterprise_services.planning.creation.request_rules import SpecRules, ensure_valid_crdb
from redis_enterprise_services.planning.keys import LOCAL_DATABASE_STEP_KEY, READ_DATABASE_STEP_KEY, on_site
from redis_enterprise_services.planning.placement import coordinator_of, resolve_cluster
from redis_enterprise_services.planning.planned import (
    PlannedResource,
    UserResourceNaming,
    active_active_planned_resources,
)
from redis_enterprise_services.planning.spec.database_defaults import DATA_PERSISTENCE_FIELD, DatabaseDefaults
from redis_enterprise_services.planning.spec.database_spec import ActiveActiveSpec, CrdbSpec
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.sequences.repeated_values import repeated_values

logger: logging.Logger = logging.getLogger(name=__name__)

DATABASE_STEP_KEYS_ON_A_SITE: tuple[str, ...] = (LOCAL_DATABASE_STEP_KEY, READ_DATABASE_STEP_KEY)


class PreparedActiveActiveCreation(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    clusters: list[ConfiguredCluster] = Field(min_length=1)
    spec: ActiveActiveSpec


class ActiveActiveCreation:
    def __init__(
        self,
        *,
        spec_rules: SpecRules,
        cluster_api: ClusterApiSettings,
        database: DatabaseSettings,
        resource_naming: UserResourceNaming,
        clusters: list[ConfiguredCluster],
        database_defaults: DatabaseDefaults,
        name_availability: NameAvailability,
        planner: ActiveActiveCreationPlanner,
    ) -> None:
        self._spec_rules: SpecRules = spec_rules
        self._cluster_api: ClusterApiSettings = cluster_api
        self._database: DatabaseSettings = database
        self._resource_naming: UserResourceNaming = resource_naming
        self._clusters: list[ConfiguredCluster] = clusters
        self._database_defaults: DatabaseDefaults = database_defaults
        self._name_availability: NameAvailability = name_availability
        self._planner: ActiveActiveCreationPlanner = planner

    def prepare(self, *, request: CreateCrdbRequest) -> PreparedActiveActiveCreation:
        self._spec_rules.ensure_valid(spec=request.spec)
        ensure_valid_crdb(crdb=request.spec.crdb, rules=self._spec_rules.redis_rules)
        clusters: list[ConfiguredCluster] = [
            resolve_cluster(clusters=self._clusters, placement=site) for site in request.target.sites
        ]
        reject_clusters_that_cannot_share_a_crdb(clusters=clusters)
        filled_database: NewDatabase = self._same_database_on_every_site(
            clusters=clusters, requested=request.spec.database
        )
        self._ensure_same_crdb_settings_on_every_site(clusters=clusters, requested=request.spec.crdb)
        logger.info(
            msg=f"creating Active-Active {filled_database.name} on {[cluster.fqdn for cluster in clusters]} "
            "is prepared"
        )
        return PreparedActiveActiveCreation(
            clusters=clusters, spec=request.spec.with_database(database=filled_database)
        )

    def task_name(self, *, prepared: PreparedActiveActiveCreation) -> str:
        return f"creating Active-Active {prepared.spec.database.name}"

    def plan(self, *, trace_id: str, prepared: PreparedActiveActiveCreation) -> SagaPlan:
        return self._planner.plan(saga_id=trace_id, clusters=prepared.clusters, spec=prepared.spec)

    def check_before_start(self, *, prepared: PreparedActiveActiveCreation) -> None:
        self._name_availability.ensure_free(
            clusters=prepared.clusters,
            requested_names=requested_names(spec=prepared.spec, resource_naming=self._resource_naming),
        )

    def fallback_cluster_url(self, *, prepared: PreparedActiveActiveCreation) -> str:
        return coordinator_of(clusters=prepared.clusters).api_url

    def succeeded_operation(
        self, *, trace_id: str, prepared: PreparedActiveActiveCreation, record: SagaRecord
    ) -> Operation:
        return succeeded_creation(
            trace_id=trace_id, database=self._database_result(prepared=prepared, record=record)
        )

    def _database_result(
        self, *, prepared: PreparedActiveActiveCreation, record: SagaRecord
    ) -> ActiveActiveDatabaseResult:
        return created_active_active_result(
            fields=self._cluster_api.fields,
            endpoints_field=self._database.endpoints_field,
            clusters=prepared.clusters,
            spec=prepared.spec,
            record=record,
            resource_naming=self._resource_naming,
        )

    def remaining_resources(
        self, *, prepared: PreparedActiveActiveCreation, record: SagaRecord, errors: ErrorSettings
    ) -> list[RemainingResource]:
        return remaining_resources(
            planned_by_step_key=self.planned_resources(prepared=prepared), record=record, errors=errors
        )

    def planned_resources(self, *, prepared: PreparedActiveActiveCreation) -> dict[str, PlannedResource]:
        return active_active_planned_resources(
            spec=prepared.spec,
            resource_naming=self._resource_naming,
            clusters=prepared.clusters,
        )

    def database_after_failure(self, *, prepared: PreparedActiveActiveCreation, record: SagaRecord) -> None:
        return None

    def cluster_of_step(self, *, prepared: PreparedActiveActiveCreation, step_key: str) -> ConfiguredCluster:
        planned: PlannedResource | None = self.planned_resources(prepared=prepared).get(step_key)
        if planned is not None:
            return planned.cluster
        return next(
            (
                cluster
                for cluster in prepared.clusters
                if step_key
                in {on_site(cluster_fqdn=cluster.fqdn, step_key=key) for key in DATABASE_STEP_KEYS_ON_A_SITE}
            ),
            coordinator_of(clusters=prepared.clusters),
        )

    def _same_database_on_every_site(
        self, *, clusters: list[ConfiguredCluster], requested: NewDatabase
    ) -> NewDatabase:
        filled: list[NewDatabase] = [
            self._database_defaults.fill_in(
                cluster=cluster, requested=requested, kind=DatabaseKind.ACTIVE_ACTIVE
            )
            for cluster in clusters
        ]
        differing: list[str] = database_differences_to_report(differing=differing_fields(values=filled))
        if differing:
            raise ConfigurationError(
                message=f"the database defaults give {differing} different values on "
                f"{[cluster.fqdn for cluster in clusters]}"
            )
        return filled[0]

    def _ensure_same_crdb_settings_on_every_site(
        self, *, clusters: list[ConfiguredCluster], requested: CrdbSpec | None
    ) -> None:
        differing: list[str] = differing_fields(
            values=[
                self._database_defaults.crdb_settings(cluster=cluster, requested=requested)
                for cluster in clusters
            ]
        )
        if differing:
            raise ConfigurationError(
                message=f"the CRDB defaults give {differing} different values on "
                f"{[cluster.fqdn for cluster in clusters]}"
            )


def reject_clusters_that_cannot_share_a_crdb(*, clusters: list[ConfiguredCluster]) -> None:
    networks: set[str] = {cluster.network for cluster in clusters}
    if len(networks) > 1:
        raise MixedNetworksError(message=f"the sites are on more than one network: {sorted(networks)}")
    repeated: set[str] = repeated_values(values=[cluster.api_url for cluster in clusters])
    if repeated:
        raise DuplicateSitesError(
            message=f"more than one site resolves to the same cluster: {sorted(repeated)}"
        )
    if len({cluster.default_user_password.get_secret_value() for cluster in clusters}) > 1:
        raise ConfigurationError(
            message="the clusters of one Active-Active database must have the same default_user_password, "
            f"and {[cluster.fqdn for cluster in clusters]} do not"
        )


def differing_fields(*, values: Sequence[BaseModel]) -> list[str]:
    return sorted(
        name
        for name in type(values[0]).model_fields
        if any(getattr(value, name) != getattr(values[0], name) for value in values)
    )


def database_differences_to_report(*, differing: list[str]) -> list[str]:
    if DATA_PERSISTENCE_FIELD in differing:
        return [name for name in differing if name not in PERSISTENCE_MODE_BY_FIELD]
    return differing


type ActiveActiveDatabaseCreation = CommandStarter[CreateCrdbRequest, PreparedActiveActiveCreation]
