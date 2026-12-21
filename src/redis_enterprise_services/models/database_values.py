# The field docstrings below are the field descriptions in the OpenAPI contract.
from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveInt
from pydantic.config import JsonDict
from pydantic.fields import FieldInfo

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


UNSET_MEANS_DEFAULT: FieldInfo = Field(json_schema_extra=with_unset_means_default)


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

    version: Annotated[str | None, UNSET_MEANS_DEFAULT] = Field(default=None, examples=["8.4"])
    """The Redis version of the database."""

    replication: Annotated[bool | None, UNSET_MEANS_DEFAULT] = Field(default=None, examples=[True])
    """Keep a replica of every shard on another node."""

    sharding: Annotated[bool | None, UNSET_MEANS_DEFAULT] = Field(default=None, examples=[False])
    """Split the data across several shards. When omitted, shards_count above 1 or shard_key_regex turn it
    on; false is refused together with either of them."""

    shards_count: int | None = Field(default=None, ge=1, le=SHARDS_COUNT_MAX, examples=[1])
    """The number of primary shards, up to 512, the Redis limit. Above 1 turns sharding on; 1 neither turns it
    on nor off. When omitted or null, a sharded database gets the service's configured shards count for the
    target, and a database without sharding gets 1."""

    shard_key_regex: NonEmptyList[ShardKeyRegex] | None = Field(
        default=None, examples=[[{"regex": ".*\\{(?<tag>.*)\\}.*"}, {"regex": "(?<tag>.*)"}]]
    )
    """How a key picks its shard, first match wins. Sending it turns sharding on. When the database is
    sharded and this is omitted, the service's configured rules apply."""

    data_persistence: Annotated[DataPersistence | None, UNSET_MEANS_DEFAULT] = Field(
        default=None, examples=["aof"]
    )
    """How the data survives a restart: not at all, periodic snapshots, or an append-only file of every
    write."""

    aof_policy: Annotated[AofPolicy | None, UNSET_MEANS_DEFAULT] = Field(
        default=None, examples=["appendfsync-every-sec"]
    )
    """Sent only together with data_persistence aof: write to disk every second, or on every write."""

    snapshot_policy: Annotated[list[SnapshotRule] | None, UNSET_MEANS_DEFAULT] = Field(
        default=None, examples=[[{"secs": 3600, "writes": 1}]]
    )
    """Sent only together with data_persistence snapshot: take a snapshot when any rule matches."""

    eviction_policy: Annotated[EvictionPolicy | None, UNSET_MEANS_DEFAULT] = Field(
        default=None, examples=["volatile-lru"]
    )
    """Which keys are removed when the database is full; noeviction refuses writes instead."""

    shards_placement: Annotated[ShardsPlacement | None, UNSET_MEANS_DEFAULT] = Field(
        default=None, examples=["dense"]
    )
    """dense: shards on as few nodes as possible. sparse: spread across the nodes."""

    proxy_policy: Annotated[ProxyPolicy | None, UNSET_MEANS_DEFAULT] = Field(
        default=None, examples=["all-master-shards"]
    )
    """Which nodes serve the database endpoint."""

    slave_ha: Annotated[bool | None, UNSET_MEANS_DEFAULT] = Field(default=None, examples=[True])
    """Move a replica to a healthy node when its node fails."""
