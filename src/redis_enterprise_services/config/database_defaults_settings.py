from typing import ClassVar

from pydantic import Field, JsonValue

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config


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
