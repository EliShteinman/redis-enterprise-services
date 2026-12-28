from redis_enterprise_services.config.clusters.configured_clusters import CLUSTERS_SECTION
from redis_enterprise_services.config.config_files import reject_unknown_sections
from redis_enterprise_services.config.defaults.database_defaults_settings import DatabaseDefaultsSettings
from redis_enterprise_services.config.defaults.naming_settings import NamingSettings
from redis_enterprise_services.config.defaults.request_limits_settings import RequestLimitsSettings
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
    reject_configured_shards_above_limit,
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
    RequestLimitsSettings,
    UserResourcesSettings,
)


def reject_inconsistent_config(*, clusters: list[ConfiguredCluster]) -> None:
    reject_unknown_sections(known={topic.section for topic in CONFIG_TOPICS} | {CLUSTERS_SECTION})
    defaults: DatabaseDefaultsSettings = DatabaseDefaultsSettings.load()
    reject_invalid_defaults_on_any_cluster(settings=defaults, clusters=clusters)
    reject_configured_shards_above_limit(
        settings=defaults, clusters=clusters, limit=RequestLimitsSettings.load().shards_count_max
    )
