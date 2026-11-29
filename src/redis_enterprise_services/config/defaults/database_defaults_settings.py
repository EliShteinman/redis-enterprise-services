from typing import ClassVar

from pydantic import Field, JsonValue

from redis_enterprise_services.config.redis_api.redis_rules_settings import RedisRulesSettings
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster


class DatabaseDefaultsSettings(TopicSettings):
    section: ClassVar[str] = "database_defaults"
    model_config = topic_config(section=section)

    database: dict[str, JsonValue] = Field(
        default_factory=lambda: {
            "version": "8.4",
            "replication": True,
            "data_persistence": "aof",
            "shards_placement": "dense",
            "proxy_policy": "all-master-shards",
        }
    )
    persistence_values: dict[str, dict[str, JsonValue]] = Field(
        default_factory=lambda: {
            "aof": {"aof_policy": "appendfsync-every-sec"},
            "snapshot": {"snapshot_policy": [{"secs": 3600, "writes": 1}]},
        }
    )
    sharding_values: dict[str, JsonValue] = Field(
        default_factory=lambda: {
            "shard_key_regex": [{"regex": ".*\\{(?<tag>.*)\\}.*"}, {"regex": "(?<tag>.*)"}],
            "shards_count": 2,
        }
    )


def reject_a_shards_count_redis_does_not_allow(
    *,
    database_defaults: DatabaseDefaultsSettings,
    clusters: list[ConfiguredCluster],
    redis_rules: RedisRulesSettings,
) -> None:
    configured: list[JsonValue] = [
        level.get("shards_count")
        for level in [
            database_defaults.database,
            database_defaults.sharding_values,
            *(level for cluster in clusters for level in cluster.database_override_levels),
        ]
    ]
    refused: list[JsonValue] = [
        value for value in configured if isinstance(value, int) and value > redis_rules.shards_count_max
    ]
    if refused:
        raise ValueError(f"shards_count {refused} is above redis_rules.shards_count_max")
