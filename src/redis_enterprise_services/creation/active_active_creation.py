import logging
from collections.abc import Sequence
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.creation.active_active_creation_result import created_active_active_result
from redis_enterprise_services.creation.database_creation import DatabaseCreation
from redis_enterprise_services.creation.requests.create_crdb_request import CreateCrdbRequest
from redis_enterprise_services.databases.new_database import (
    DATA_PERSISTENCE_FIELD,
    PERSISTENCE_MODE_BY_FIELD,
    NewDatabase,
)
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.exceptions.planning import DuplicateSitesError, MixedNetworksError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveDatabaseResult,
)
from redis_enterprise_services.planning.active_active_creation_planner import ActiveActiveCreationPlanner
from redis_enterprise_services.planning.name_availability import NameAvailability, requested_names
from redis_enterprise_services.planning.placement import SitePlacement, resolve_cluster
from redis_enterprise_services.planning.planned import (
    PlannedResource,
    UserResourceNaming,
    planned_active_active_creation,
)
from redis_enterprise_services.planning.request_rules import SpecRules
from redis_enterprise_services.planning.site import Sites
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.spec.database_spec import ActiveActiveSpec, CrdbSpec
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.sequences.repeated_values import repeated_values

logger: logging.Logger = logging.getLogger(name=__name__)


class PreparedActiveActiveCreation(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    sites: Sites
    spec: ActiveActiveSpec


class ActiveActiveCreation:
    def __init__(
        self,
        *,
        spec_rules: SpecRules,
        resource_naming: UserResourceNaming,
        clusters: list[ConfiguredCluster],
        database_defaults: DatabaseDefaults,
        name_availability: NameAvailability,
        planner: ActiveActiveCreationPlanner,
    ) -> None:
        self._spec_rules: SpecRules = spec_rules
        self._resource_naming: UserResourceNaming = resource_naming
        self._clusters: list[ConfiguredCluster] = clusters
        self._database_defaults: DatabaseDefaults = database_defaults
        self._name_availability: NameAvailability = name_availability
        self._planner: ActiveActiveCreationPlanner = planner

    def prepare(self, *, creation_request: CreateCrdbRequest) -> PreparedActiveActiveCreation:
        self._spec_rules.ensure_valid(spec=creation_request.spec)
        clusters: list[ConfiguredCluster] = self._clusters_of(sites=creation_request.target.sites)
        reject_clusters_that_cannot_share_a_crdb(clusters=clusters)
        filled_database: NewDatabase = self._same_database_on_every_site(
            clusters=clusters, requested=creation_request.spec.database
        )
        self._ensure_same_crdb_settings_on_every_site(clusters=clusters, requested=creation_request.spec.crdb)
        logger.info(
            msg=f"creating Active-Active {filled_database.name} on {[cluster.fqdn for cluster in clusters]} "
            "is prepared"
        )
        return PreparedActiveActiveCreation(
            sites=Sites.of_crdb(clusters=clusters),
            spec=creation_request.spec.with_database(database=filled_database),
        )

    def task_name(self, *, prepared_creation: PreparedActiveActiveCreation) -> str:
        return f"creating Active-Active {prepared_creation.spec.database.name}"

    def plan(self, *, trace_id: str, prepared_creation: PreparedActiveActiveCreation) -> SagaPlan:
        return self._planner.plan(
            saga_id=trace_id, sites=prepared_creation.sites, spec=prepared_creation.spec
        )

    def ensure_names_free(self, *, prepared_creation: PreparedActiveActiveCreation) -> None:
        self._name_availability.ensure_free(
            clusters=prepared_creation.sites.clusters,
            requested_names=requested_names(
                spec=prepared_creation.spec, resource_naming=self._resource_naming
            ),
        )

    def fallback_cluster_url(self, *, prepared_creation: PreparedActiveActiveCreation) -> str:
        return prepared_creation.sites.coordinator.cluster.api_url

    def database_result(
        self, *, prepared_creation: PreparedActiveActiveCreation, record: SagaRecord
    ) -> ActiveActiveDatabaseResult:
        return created_active_active_result(
            sites=prepared_creation.sites,
            spec=prepared_creation.spec,
            record=record,
            resource_naming=self._resource_naming,
        )

    def planned_resources(self, *, prepared_creation: PreparedActiveActiveCreation) -> list[PlannedResource]:
        return planned_active_active_creation(
            spec=prepared_creation.spec,
            resource_naming=self._resource_naming,
            sites=prepared_creation.sites,
        )

    def cluster_of_step(
        self, *, prepared_creation: PreparedActiveActiveCreation, step_key: str
    ) -> ConfiguredCluster:
        return prepared_creation.sites.cluster_of_step(step_key=step_key)

    def _clusters_of(self, *, sites: list[SitePlacement]) -> list[ConfiguredCluster]:
        return [resolve_cluster(clusters=self._clusters, placement=site) for site in sites]

    def _same_database_on_every_site(
        self, *, clusters: list[ConfiguredCluster], requested: NewDatabase
    ) -> NewDatabase:
        filled_per_site: list[NewDatabase] = [
            self._database_defaults.fill_in(
                cluster=cluster, requested=requested, kind=DatabaseKind.ACTIVE_ACTIVE
            )
            for cluster in clusters
        ]
        differing: list[str] = database_differences_to_report(
            differing=differing_fields(values=filled_per_site)
        )
        if differing:
            raise differing_defaults_error(defaults="database", differing=differing, clusters=clusters)
        return filled_per_site[0]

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
            raise differing_defaults_error(defaults="CRDB", differing=differing, clusters=clusters)


def reject_clusters_that_cannot_share_a_crdb(*, clusters: list[ConfiguredCluster]) -> None:
    reject_mixed_networks(clusters=clusters)
    reject_repeated_clusters(clusters=clusters)
    reject_different_default_user_passwords(clusters=clusters)


def reject_mixed_networks(*, clusters: list[ConfiguredCluster]) -> None:
    networks: list[str] = sorted({cluster.network for cluster in clusters})
    match networks:
        case [] | [_]:
            return
        case _:
            raise MixedNetworksError(message=f"the sites are on more than one network: {networks}")


def reject_repeated_clusters(*, clusters: list[ConfiguredCluster]) -> None:
    repeated: set[str] = repeated_values(values=[cluster.api_url for cluster in clusters])
    if repeated:
        raise DuplicateSitesError(
            message=f"more than one site resolves to the same cluster: {sorted(repeated)}"
        )


def reject_different_default_user_passwords(*, clusters: list[ConfiguredCluster]) -> None:
    passwords: list[str] = list({cluster.default_user_password.get_secret_value() for cluster in clusters})
    match passwords:
        case [] | [_]:
            return
        case _:
            raise ConfigurationError(
                message="the clusters of one Active-Active database must have the same "
                f"default_user_password, and {[cluster.fqdn for cluster in clusters]} do not"
            )


def differing_defaults_error(
    *, defaults: str, differing: list[str], clusters: list[ConfiguredCluster]
) -> ConfigurationError:
    return ConfigurationError(
        message=f"the {defaults} defaults give {differing} different values on "
        f"{[cluster.fqdn for cluster in clusters]}"
    )


def differing_fields(*, values: Sequence[BaseModel]) -> list[str]:
    first: BaseModel = values[0]
    return sorted(
        name
        for name in type(first).model_fields
        if any(getattr(value, name) != getattr(first, name) for value in values)
    )


def database_differences_to_report(*, differing: list[str]) -> list[str]:
    if DATA_PERSISTENCE_FIELD in differing:
        return [name for name in differing if name not in PERSISTENCE_MODE_BY_FIELD]
    return differing


type ActiveActiveDatabaseCreation = DatabaseCreation[CreateCrdbRequest, PreparedActiveActiveCreation]
