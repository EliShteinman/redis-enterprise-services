# The field docstrings below are the field descriptions in the OpenAPI contract.
from operator import is_not_none
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveInt
from pydantic.config import JsonDict

from redis_enterprise_services.consts.redis_rules import SHARDS_COUNT_MAX
from redis_enterprise_services.models.non_empty import NonEmptyList

type DataPersistence = Literal["disabled", "snapshot", "aof"]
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
type AofPolicy = Literal["appendfsync-every-sec", "appendfsync-always"]
type ShardsPlacement = Literal["dense", "sparse"]
type ProxyPolicy = Literal["single", "all-master-shards", "all-nodes"]

UNSET_MEANS_DEFAULT_DESCRIPTION: str = (
    " When omitted or null, the service's configured default for the target applies,"
    " or else Redis's own default."
)


def with_unset_means_default(schema: JsonDict) -> None:
    schema["description"] = f"{schema['description']}{UNSET_MEANS_DEFAULT_DESCRIPTION}"


class ShardKeyRegex(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid", frozen=True, use_attribute_docstrings=True
    )

    regex: str = Field(examples=[".*\\{(?<tag>.*)\\}.*"])
    """A regex whose named group `tag` is the part of the key that picks the shard."""


class SnapshotRule(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid", frozen=True, use_attribute_docstrings=True
    )

    secs: PositiveInt = Field(examples=[3600])
    """Seconds since the last snapshot."""

    writes: PositiveInt = Field(examples=[1])
    """Keys changed since the last snapshot."""


class DatabaseValues(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid", frozen=True, use_attribute_docstrings=True
    )

    version: str | None = Field(default=None, examples=["8.4"], json_schema_extra=with_unset_means_default)
    """The Redis version of the database."""

    replication: bool | None = Field(
        default=None, examples=[True], json_schema_extra=with_unset_means_default
    )
    """Keep a replica of every shard on another node."""

    sharding: bool | None = Field(default=None, examples=[False], json_schema_extra=with_unset_means_default)
    """Split the data across several shards. When omitted, shards_count above 1 or shard_key_regex turn it
    on; false is refused together with either of them."""

    shards_count: int | None = Field(default=None, ge=1, le=SHARDS_COUNT_MAX, examples=[1])
    """The number of primary shards, up to the configured limit. Above 1 turns sharding on; 1 neither turns
    it on nor off. When omitted or null, a sharded database gets the service's configured shards count for the
    target, and a database without sharding gets 1."""

    shard_key_regex: NonEmptyList[ShardKeyRegex] | None = Field(
        default=None, examples=[[{"regex": ".*\\{(?<tag>.*)\\}.*"}, {"regex": "(?<tag>.*)"}]]
    )
    """How a key picks its shard, first match wins. Sending it turns sharding on. When the database is
    sharded and this is omitted, the service's configured rules apply."""

    data_persistence: DataPersistence | None = Field(
        default=None, examples=["aof"], json_schema_extra=with_unset_means_default
    )
    """How the data survives a restart: not at all, periodic snapshots, or an append-only file of every
    write."""

    aof_policy: AofPolicy | None = Field(
        default=None, examples=["appendfsync-every-sec"], json_schema_extra=with_unset_means_default
    )
    """Sent only together with data_persistence aof: write to disk every second, or on every write."""

    snapshot_policy: list[SnapshotRule] | None = Field(
        default=None, examples=[[{"secs": 3600, "writes": 1}]], json_schema_extra=with_unset_means_default
    )
    """Sent only together with data_persistence snapshot: take a snapshot when any rule matches."""

    eviction_policy: EvictionPolicy | None = Field(
        default=None, examples=["volatile-lru"], json_schema_extra=with_unset_means_default
    )
    """Which keys are removed when the database is full; noeviction refuses writes instead."""

    shards_placement: ShardsPlacement | None = Field(
        default=None, examples=["dense"], json_schema_extra=with_unset_means_default
    )
    """dense: shards on as few nodes as possible. sparse: spread across the nodes."""

    proxy_policy: ProxyPolicy | None = Field(
        default=None, examples=["all-master-shards"], json_schema_extra=with_unset_means_default
    )
    """Which nodes serve the database endpoint."""

    slave_ha: bool | None = Field(default=None, examples=[True], json_schema_extra=with_unset_means_default)
    """Move a replica to a healthy node when its node fails."""

    def overridden_by(self, *, other: DatabaseValues) -> DatabaseValues:
        return self.model_copy(update={name: value for name, value in other if is_not_none(value)})

    def filled_field_names(self) -> list[str]:
        return [name for name, value in self if is_not_none(value)]
