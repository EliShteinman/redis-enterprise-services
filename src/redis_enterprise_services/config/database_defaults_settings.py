from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.enums.database import DatabaseKind


def default_persistence_values() -> dict[str, dict[str, JsonValue]]:
    return {
        "aof": {"aof_policy": "appendfsync-every-sec"},
        "snapshot": {"snapshot_policy": [{"secs": 3600, "writes": 1}]},
    }


def default_sharding_values() -> dict[str, JsonValue]:
    return {
        "shard_key_regex": [{"regex": ".*\\{(?<tag>.*)\\}.*"}, {"regex": "(?<tag>.*)"}],
        "shards_count": 2,
    }


def default_database_values(*, eviction_policy: str) -> dict[str, JsonValue]:
    return {
        "version": "8.4",
        "replication": True,
        "data_persistence": "aof",
        "shards_placement": "dense",
        "proxy_policy": "all-master-shards",
        "sharding": False,
        "slave_ha": False,
        "eviction_policy": eviction_policy,
    }


class DatabaseKindDefaults(BaseModel):
    model_config = ConfigDict(extra="forbid")

    database: dict[str, JsonValue]
    persistence_values: dict[str, dict[str, JsonValue]] = Field(default_factory=default_persistence_values)
    sharding_values: dict[str, JsonValue] = Field(default_factory=default_sharding_values)


class SingleSiteDefaults(DatabaseKindDefaults):
    database: dict[str, JsonValue] = Field(
        default_factory=lambda: default_database_values(eviction_policy="volatile-lru")
    )


MIN_CRDB_COMPRESSION: int = 0
MAX_CRDB_COMPRESSION: int = 6


class CrdbCreationSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    causal_consistency: bool = False
    encryption: bool = False
    compression: int = Field(default=3, ge=MIN_CRDB_COMPRESSION, le=MAX_CRDB_COMPRESSION)


class ActiveActiveDefaults(DatabaseKindDefaults):
    database: dict[str, JsonValue] = Field(
        default_factory=lambda: default_database_values(eviction_policy="noeviction")
    )
    crdb: CrdbCreationSettings = Field(default_factory=CrdbCreationSettings)


class DatabaseDefaultsSettings(TopicSettings):
    section: ClassVar[str] = "database_defaults"
    model_config = topic_config(section=section)

    single_site: SingleSiteDefaults = Field(default_factory=SingleSiteDefaults)
    active_active: ActiveActiveDefaults = Field(default_factory=ActiveActiveDefaults)

    def of_kind(self, *, kind: DatabaseKind) -> DatabaseKindDefaults:
        return self.active_active if kind is DatabaseKind.ACTIVE_ACTIVE else self.single_site
