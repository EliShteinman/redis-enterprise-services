from redis_enterprise_services.config.clusters.cluster_tree import CLUSTERS_SECTION
from redis_enterprise_services.config.config_files import reject_unknown_sections
from redis_enterprise_services.config.defaults.database_defaults_settings import (
    DatabaseDefaultsSettings,
    reject_a_crdb_compression_redis_does_not_allow,
    reject_a_shards_count_redis_does_not_allow,
)
from redis_enterprise_services.config.defaults.naming_settings import (
    NamingSettings,
    reject_a_name_limit_redis_does_not_allow,
)
from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.config.redis_api.redis_api_settings import (
    AclApiSettings,
    ActionSettings,
    ClusterApiSettings,
    CrdbSettings,
    DatabaseSettings,
    RoleApiSettings,
    UserApiSettings,
    reject_list_fields_the_delete_check_cannot_work_with,
)
from redis_enterprise_services.config.redis_api.redis_names_settings import RedisNamesSettings
from redis_enterprise_services.config.redis_api.redis_rules_settings import RedisRulesSettings
from redis_enterprise_services.config.service.api_settings import ApiSettings
from redis_enterprise_services.config.service.background_settings import BackgroundSettings
from redis_enterprise_services.config.service.edge_settings import EdgeSettings
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.config.service.liveness_settings import LivenessSettings
from redis_enterprise_services.config.service.log_settings import LogSettings
from redis_enterprise_services.config.service.saga_settings import SagaSettings
from redis_enterprise_services.config.service.server_settings import ServerSettings
from redis_enterprise_services.config.service.state_settings import StateSettings
from redis_enterprise_services.config.service.telemetry_settings import TelemetrySettings
from redis_enterprise_services.config.topic_settings import TopicSettings
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.spec.database_defaults_validation import (
    reject_invalid_defaults_on_any_cluster,
)

CONFIG_TOPICS: tuple[type[TopicSettings], ...] = (
    LogSettings,
    ServerSettings,
    ApiSettings,
    TelemetrySettings,
    EdgeSettings,
    StateSettings,
    SagaSettings,
    BackgroundSettings,
    LivenessSettings,
    ErrorSettings,
    ClusterApiSettings,
    ActionSettings,
    DatabaseSettings,
    CrdbSettings,
    AclApiSettings,
    RoleApiSettings,
    UserApiSettings,
    DatabaseDefaultsSettings,
    RedisNamesSettings,
    RedisRulesSettings,
    NamingSettings,
    UserResourcesSettings,
)


def reject_inconsistent_config(*, clusters: list[ConfiguredCluster]) -> None:
    reject_unknown_sections(known={topic.section for topic in CONFIG_TOPICS} | {CLUSTERS_SECTION})
    redis_names: RedisNamesSettings = RedisNamesSettings.load()
    redis_rules: RedisRulesSettings = RedisRulesSettings.load()
    database_defaults: DatabaseDefaultsSettings = DatabaseDefaultsSettings.load()
    reject_a_name_limit_redis_does_not_allow(naming=NamingSettings.load(), redis_names=redis_names)
    reject_a_shards_count_redis_does_not_allow(
        database_defaults=database_defaults, clusters=clusters, redis_rules=redis_rules
    )
    reject_a_crdb_compression_redis_does_not_allow(
        database_defaults=database_defaults, clusters=clusters, redis_rules=redis_rules
    )
    reject_list_fields_the_delete_check_cannot_work_with(
        cluster_api=ClusterApiSettings.load(), database=DatabaseSettings.load(), user=UserApiSettings.load()
    )
    reject_invalid_defaults_on_any_cluster(settings=database_defaults, clusters=clusters)
