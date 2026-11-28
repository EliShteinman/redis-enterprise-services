import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.config.redis_api_settings import ClusterApiSettings, DatabaseSettings
from redis_enterprise_services.config.redis_names_settings import NameLimit, RedisNamesSettings
from redis_enterprise_services.config.redis_rules_settings import RedisRulesSettings
from redis_enterprise_services.configured_cluster import ConfiguredCluster
from redis_enterprise_services.creation.creation_result import created_database_result
from redis_enterprise_services.creation.database_creation import DatabaseCreation
from redis_enterprise_services.creation.requests.create_database_request import CreateDatabaseRequest
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.operations.results.database_result import DatabaseResult
from redis_enterprise_services.planning.name_availability import NameAvailability, requested_names
from redis_enterprise_services.planning.name_rules import ensure_valid_name, ensure_valid_user_names
from redis_enterprise_services.planning.placement import resolve_cluster
from redis_enterprise_services.planning.planned import (
    PlannedResource,
    UserResourceNaming,
    planned_resources_by_step_key,
)
from redis_enterprise_services.planning.request_rules import ensure_valid_users
from redis_enterprise_services.planning.single_site_creation_planner import SingleSiteCreationPlanner
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan

logger: logging.Logger = logging.getLogger(name=__name__)


class PreparedCreation(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ConfiguredCluster
    spec: DatabaseSpec


class SingleSiteCreation:
    def __init__(
        self,
        *,
        database_name_limit: NameLimit,
        redis_names: RedisNamesSettings,
        redis_rules: RedisRulesSettings,
        cluster_api: ClusterApiSettings,
        database: DatabaseSettings,
        resource_naming: UserResourceNaming,
        clusters: list[ConfiguredCluster],
        database_defaults: DatabaseDefaults,
        name_availability: NameAvailability,
        planner: SingleSiteCreationPlanner,
    ) -> None:
        self._database_name_limit: NameLimit = database_name_limit
        self._redis_names: RedisNamesSettings = redis_names
        self._redis_rules: RedisRulesSettings = redis_rules
        self._cluster_api: ClusterApiSettings = cluster_api
        self._database: DatabaseSettings = database
        self._resource_naming: UserResourceNaming = resource_naming
        self._clusters: list[ConfiguredCluster] = clusters
        self._database_defaults: DatabaseDefaults = database_defaults
        self._name_availability: NameAvailability = name_availability
        self._planner: SingleSiteCreationPlanner = planner

    def prepare(self, *, creation_request: CreateDatabaseRequest) -> PreparedCreation:
        requested_database: NewDatabase = creation_request.spec.database
        ensure_valid_name(name=requested_database.name, limit=self._database_name_limit)
        ensure_valid_user_names(
            spec=creation_request.spec, naming=self._resource_naming, redis_names=self._redis_names
        )
        ensure_valid_users(users=creation_request.spec.users, rules=self._redis_rules)
        cluster: ConfiguredCluster = resolve_cluster(
            clusters=self._clusters, placement=creation_request.target.site
        )
        filled_database: NewDatabase = self._database_defaults.fill_in(
            cluster=cluster, requested=requested_database, kind=DatabaseKind.SINGLE_SITE
        )
        logger.info(msg=f"creating {filled_database.name} on {cluster.fqdn} is prepared")
        return PreparedCreation(
            cluster=cluster, spec=creation_request.spec.with_database(database=filled_database)
        )

    def task_name(self, *, prepared_creation: PreparedCreation) -> str:
        return f"creating {prepared_creation.spec.database.name}"

    def plan(self, *, trace_id: str, prepared_creation: PreparedCreation) -> SagaPlan:
        return self._planner.plan(cluster=prepared_creation.cluster, spec=prepared_creation.spec)

    def ensure_names_free(self, *, prepared_creation: PreparedCreation) -> None:
        self._name_availability.ensure_free(
            clusters=[prepared_creation.cluster],
            requested_names=requested_names(
                spec=prepared_creation.spec, resource_naming=self._resource_naming
            ),
        )

    def fallback_cluster_url(self, *, prepared_creation: PreparedCreation) -> str:
        return prepared_creation.cluster.api_url

    def database_result(self, *, prepared_creation: PreparedCreation, record: SagaRecord) -> DatabaseResult:
        return created_database_result(
            fields=self._cluster_api.fields,
            endpoints_field=self._database.endpoints_field,
            cluster=prepared_creation.cluster,
            spec=prepared_creation.spec,
            record=record,
            resource_naming=self._resource_naming,
        )

    def planned_resources(self, *, prepared_creation: PreparedCreation) -> dict[str, PlannedResource]:
        return planned_resources_by_step_key(
            spec=prepared_creation.spec,
            resource_naming=self._resource_naming,
            cluster=prepared_creation.cluster,
        )

    def cluster_of_step(self, *, prepared_creation: PreparedCreation, step_key: str) -> ConfiguredCluster:
        return prepared_creation.cluster


type SingleSiteDatabaseCreation = DatabaseCreation[CreateDatabaseRequest, PreparedCreation]
