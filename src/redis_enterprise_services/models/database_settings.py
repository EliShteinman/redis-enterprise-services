from typing import ClassVar, Self

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.models.database_values import ShardKeyRegex, SnapshotRule


class DatabaseSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)

    memory_size: int | None = None
    replication: bool | None = None
    shards_count: int | None = None
    data_persistence: str | None = None
    aof_policy: str | None = None
    snapshot_policy: list[SnapshotRule] | None = None
    eviction_policy: str | None = None
    shards_placement: str | None = None
    proxy_policy: str | None = None
    slave_ha: bool | None = None

    def value_of(self, *, field: str) -> JsonValue:
        return self.model_dump(mode="json", include={field})[field]

    def completed_by(self, *, other: Self) -> Self:
        return self.model_validate(
            obj={**other.model_dump(exclude_none=True), **self.model_dump(exclude_none=True)}
        )


class HeldDatabaseSettings(DatabaseSettings):
    version: str | None = None
    sharding: bool | None = None
    shard_key_regex: list[ShardKeyRegex] | None = None


class LocalCrdbDatabaseSettings(HeldDatabaseSettings):
    crdt_causal_consistency: bool | None = None
