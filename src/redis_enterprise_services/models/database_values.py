from typing import Literal

from pydantic import BaseModel, ConfigDict, PositiveInt

from redis_enterprise_services.models.non_empty import NonEmptyList

type DataPersistence = Literal["disabled", "snapshot", "aof"]
type AofPolicy = Literal["appendfsync-every-sec", "appendfsync-always"]
type EvictionPolicy = Literal[
    "volatile-lru",
    "volatile-ttl",
    "volatile-random",
    "allkeys-lru",
    "allkeys-random",
    "noeviction",
    "volatile-lfu",
    "allkeys-lfu",
    "allkeys-lrm",
    "volatile-lrm",
]
type ShardsPlacement = Literal["dense", "sparse"]
type ProxyPolicy = Literal["single", "all-master-shards", "all-nodes"]


class ShardKeyRegex(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    regex: str


class SnapshotRule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    secs: PositiveInt
    writes: PositiveInt


class DatabaseValues(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: str | None = None
    replication: bool | None = None
    sharding: bool | None = None
    shards_count: PositiveInt | None = None
    shard_key_regex: NonEmptyList[ShardKeyRegex] | None = None
    data_persistence: DataPersistence | None = None
    aof_policy: AofPolicy | None = None
    snapshot_policy: list[SnapshotRule] | None = None
    eviction_policy: EvictionPolicy | None = None
    shards_placement: ShardsPlacement | None = None
    proxy_policy: ProxyPolicy | None = None
    slave_ha: bool | None = None
