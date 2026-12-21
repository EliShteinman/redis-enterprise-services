from operator import is_not_none
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.consts.redis_rules import (
    CRDB_COMPRESSION_MAX,
    CRDB_COMPRESSION_MIN,
    SHARDS_COUNT_MAX,
)
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.models.database_values import (
    DatabaseValues,
    EvictionPolicy,
    ShardKeyRegex,
    SnapshotRule,
)

DEFAULT_SHARDING_VALUES: DatabaseValues = DatabaseValues(
    shard_key_regex=[ShardKeyRegex(regex=".*\\{(?<tag>.*)\\}.*"), ShardKeyRegex(regex="(?<tag>.*)")],
    shards_count=2,
)


def default_database_values(*, eviction_policy: EvictionPolicy) -> DatabaseValues:
    return DatabaseValues(
        version="8.4",
        replication=True,
        data_persistence="aof",
        shards_placement="dense",
        proxy_policy="all-master-shards",
        sharding=False,
        slave_ha=False,
        eviction_policy=eviction_policy,
    )


class PersistenceValues(BaseModel):
    model_config = ConfigDict(extra="forbid")

    aof: DatabaseValues = DatabaseValues(aof_policy="appendfsync-every-sec")
    snapshot: DatabaseValues = DatabaseValues(snapshot_policy=[SnapshotRule(secs=3600, writes=1)])

    def of_mode(self, *, mode: str) -> DatabaseValues:
        match mode:
            case "aof":
                return self.aof
            case "snapshot":
                return self.snapshot
            case _:
                return DatabaseValues()


class DatabaseKindDefaults(BaseModel):
    model_config = ConfigDict(extra="forbid")

    database: DatabaseValues
    persistence_values: PersistenceValues = PersistenceValues()
    sharding_values: DatabaseValues = DEFAULT_SHARDING_VALUES


class SingleSiteDefaults(DatabaseKindDefaults):
    database: DatabaseValues = default_database_values(eviction_policy="volatile-lru")


class CrdbCreationSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    causal_consistency: bool = False
    encryption: bool = False
    compression: int = 3


class ActiveActiveDefaults(DatabaseKindDefaults):
    database: DatabaseValues = default_database_values(eviction_policy="noeviction")
    crdb: CrdbCreationSettings = CrdbCreationSettings()


class DatabaseDefaultsSettings(TopicSettings):
    section: ClassVar[str] = "database_defaults"
    model_config = topic_config(section=section)

    single_site: SingleSiteDefaults = SingleSiteDefaults()
    active_active: ActiveActiveDefaults = ActiveActiveDefaults()

    def of_kind(self, *, kind: DatabaseKind) -> DatabaseKindDefaults:
        return self.active_active if kind is DatabaseKind.ACTIVE_ACTIVE else self.single_site


def reject_shards_count_above_redis_limit(
    *, database_defaults: DatabaseDefaultsSettings, clusters: list[ConfiguredCluster]
) -> None:
    refused: list[int] = [
        level.shards_count
        for level in configured_database_levels(database_defaults=database_defaults, clusters=clusters)
        if level.shards_count and level.shards_count > SHARDS_COUNT_MAX
    ]
    if refused:
        raise ValueError(f"shards_count {refused} is above the Redis limit of {SHARDS_COUNT_MAX}")


def configured_database_levels(
    *, database_defaults: DatabaseDefaultsSettings, clusters: list[ConfiguredCluster]
) -> list[DatabaseValues]:
    kind_defaults: list[DatabaseKindDefaults] = [
        database_defaults.single_site,
        database_defaults.active_active,
    ]
    default_levels: list[DatabaseValues] = [
        level for defaults in kind_defaults for level in (defaults.database, defaults.sharding_values)
    ]
    cluster_override_levels: list[DatabaseValues] = [
        level
        for cluster in clusters
        for level in (*cluster.database_override_levels, *cluster.active_active_database_override_levels)
    ]
    return [*default_levels, *cluster_override_levels]


def reject_crdb_compression_outside_redis_range(
    *, database_defaults: DatabaseDefaultsSettings, clusters: list[ConfiguredCluster]
) -> None:
    cluster_overrides: list[int] = list(
        filter(is_not_none, (cluster.crdb_overrides.compression for cluster in clusters))
    )
    configured: list[int] = [database_defaults.active_active.crdb.compression, *cluster_overrides]
    refused: list[int] = [value for value in configured if not is_allowed_compression(compression=value)]
    if refused:
        raise ValueError(
            f"CRDB compression {refused} is outside the Redis range "
            f"{CRDB_COMPRESSION_MIN}..{CRDB_COMPRESSION_MAX}"
        )


def is_allowed_compression(*, compression: int) -> bool:
    return CRDB_COMPRESSION_MIN <= compression <= CRDB_COMPRESSION_MAX
