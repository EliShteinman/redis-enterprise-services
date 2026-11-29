from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from redis_enterprise_services.config.redis_api.redis_rules_settings import RedisRulesSettings
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster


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


class CrdbCreationSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    causal_consistency: bool = False
    encryption: bool = False
    compression: int = 3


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


def reject_a_shards_count_redis_does_not_allow(
    *,
    database_defaults: DatabaseDefaultsSettings,
    clusters: list[ConfiguredCluster],
    redis_rules: RedisRulesSettings,
) -> None:
    kinds: list[DatabaseKindDefaults] = [database_defaults.single_site, database_defaults.active_active]
    configured: list[JsonValue] = [
        level.get("shards_count")
        for level in [
            *(values for kind in kinds for values in (kind.database, kind.sharding_values)),
            *(
                level
                for cluster in clusters
                for level in [
                    *cluster.database_override_levels,
                    *cluster.active_active_database_override_levels,
                ]
            ),
        ]
    ]
    refused: list[JsonValue] = [
        value for value in configured if isinstance(value, int) and value > redis_rules.shards_count_max
    ]
    if refused:
        raise ValueError(f"shards_count {refused} is above redis_rules.shards_count_max")


def reject_a_crdb_compression_redis_does_not_allow(
    *,
    database_defaults: DatabaseDefaultsSettings,
    clusters: list[ConfiguredCluster],
    redis_rules: RedisRulesSettings,
) -> None:
    configured: list[JsonValue] = [
        database_defaults.active_active.crdb.compression,
        *(
            cluster.crdb_overrides["compression"]
            for cluster in clusters
            if "compression" in cluster.crdb_overrides
        ),
    ]
    refused: list[JsonValue] = [
        value
        for value in configured
        if not (isinstance(value, int) and redis_rules.compression_is_allowed(compression=value))
    ]
    if refused:
        raise ValueError(
            f"CRDB compression {refused} is outside redis_rules "
            f"{redis_rules.crdb_compression_min}..{redis_rules.crdb_compression_max}"
        )
