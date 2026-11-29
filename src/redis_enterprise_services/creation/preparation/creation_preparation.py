import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.config.redis_api.redis_names_settings import NameLimit, RedisNamesSettings
from redis_enterprise_services.config.redis_api.redis_rules_settings import RedisRulesSettings
from redis_enterprise_services.creation.requests.create_database_request import CreateDatabaseRequest
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.name_rules import ensure_valid_name, ensure_valid_user_names
from redis_enterprise_services.planning.placement import resolve_cluster
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.request_rules import ensure_valid_database, ensure_valid_users
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec

logger: logging.Logger = logging.getLogger(name=__name__)


class PreparedCreation(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ConfiguredCluster
    spec: DatabaseSpec


class CreationPreparation:
    def __init__(
        self,
        *,
        database_name_limit: NameLimit,
        redis_names: RedisNamesSettings,
        redis_rules: RedisRulesSettings,
        resource_naming: UserResourceNaming,
        clusters: list[ConfiguredCluster],
        database_defaults: DatabaseDefaults,
    ) -> None:
        self._database_name_limit: NameLimit = database_name_limit
        self._redis_names: RedisNamesSettings = redis_names
        self._redis_rules: RedisRulesSettings = redis_rules
        self._resource_naming: UserResourceNaming = resource_naming
        self._clusters: list[ConfiguredCluster] = clusters
        self._database_defaults: DatabaseDefaults = database_defaults

    def prepare(self, *, creation_request: CreateDatabaseRequest) -> PreparedCreation:
        requested_database: NewDatabase = creation_request.spec.database
        ensure_valid_name(name=requested_database.name, limit=self._database_name_limit)
        ensure_valid_user_names(
            spec=creation_request.spec, naming=self._resource_naming, redis_names=self._redis_names
        )
        ensure_valid_database(database=creation_request.spec.database, rules=self._redis_rules)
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
