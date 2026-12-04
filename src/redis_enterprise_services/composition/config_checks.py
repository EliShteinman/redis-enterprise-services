from redis_enterprise_services.config.clusters.cluster_tree import CLUSTERS_SECTION
from redis_enterprise_services.config.config_files import reject_unknown_sections
from redis_enterprise_services.config.defaults.database_defaults_settings import (
    DatabaseDefaultsSettings,
    reject_a_crdb_compression_redis_does_not_allow,
    reject_a_shards_count_redis_does_not_allow,
)
from redis_enterprise_services.config.defaults.naming_settings import NamingSettings
from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.config.redis_api.redis_api_settings import (
    ActionSettings,
    CrdbSettings,
    DatabaseSettings,
)
from redis_enterprise_services.config.service.api_settings import ApiSettings
from redis_enterprise_services.config.service.background_settings import BackgroundSettings
from redis_enterprise_services.config.service.cluster_client_settings import ClusterClientSettings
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
    ClusterClientSettings,
    StateSettings,
    SagaSettings,
    BackgroundSettings,
    LivenessSettings,
    ActionSettings,
    DatabaseSettings,
    CrdbSettings,
    DatabaseDefaultsSettings,
    NamingSettings,
    UserResourcesSettings,
)


def reject_inconsistent_config(*, clusters: list[ConfiguredCluster]) -> None:
    reject_unknown_sections(known={topic.section for topic in CONFIG_TOPICS} | {CLUSTERS_SECTION})
    database_defaults: DatabaseDefaultsSettings = DatabaseDefaultsSettings.load()
    reject_a_shards_count_redis_does_not_allow(database_defaults=database_defaults, clusters=clusters)
    reject_a_crdb_compression_redis_does_not_allow(database_defaults=database_defaults, clusters=clusters)
    reject_invalid_defaults_on_any_cluster(settings=database_defaults, clusters=clusters)
