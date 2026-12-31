from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.consts.redis_rules import CRDB_COMPRESSION_MAX, CRDB_COMPRESSION_MIN
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.models.crdb_values import CrdbValues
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
        return getattr(self, mode, DatabaseValues())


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
    compression: int = Field(default=3, ge=CRDB_COMPRESSION_MIN, le=CRDB_COMPRESSION_MAX)

    def overridden_by(self, *, other: CrdbValues) -> CrdbCreationSettings:
        return CrdbCreationSettings.model_validate(
            obj=self.model_dump() | other.model_dump(exclude_none=True)
        )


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
