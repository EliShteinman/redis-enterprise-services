from typing import Annotated, ClassVar, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator
from pydantic.config import JsonDict
from pydantic.fields import FieldInfo

from redis_enterprise_services.resources.models import NamedSpec

type DataPersistence = Literal["disabled", "snapshot", "aof"]

PERSISTENCE_MODE_BY_FIELD: dict[str, DataPersistence] = {"aof_policy": "aof", "snapshot_policy": "snapshot"}

SHARDING_FIELD: str = "sharding"
SHARD_KEY_REGEX_FIELD: str = "shard_key_regex"
SHARDS_COUNT_FIELD: str = "shards_count"
SINGLE_SHARD: int = 1
SHARDING_OFF_CONTRADICTION: str = (
    "shard_key_regex and shards_count above 1 do not go together with sharding false"
)

UNSET_MEANS_DEFAULT_DESCRIPTION: str = (
    " When omitted or null, the service's configured default for the target applies,"
    " or else Redis's own default."
)


def with_unset_means_default(schema: JsonDict) -> None:
    schema["description"] = f"{schema['description']}{UNSET_MEANS_DEFAULT_DESCRIPTION}"


UNSET_MEANS_DEFAULT: FieldInfo = Field(json_schema_extra=with_unset_means_default)


class ShardKeyRegex(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    regex: str = Field(examples=[".*\\{(?<tag>.*)\\}.*"])
    """A regex whose named group `tag` is the part of the key that picks the shard."""


class SnapshotRule(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    secs: PositiveInt = Field(examples=[3600])
    """Seconds since the last snapshot."""

    writes: PositiveInt = Field(examples=[1])
    """Keys changed since the last snapshot."""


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


class DatabaseOptions(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    version: Annotated[str | None, UNSET_MEANS_DEFAULT] = Field(default=None, examples=["8.4"])
    """The Redis version of the database."""

    replication: Annotated[bool | None, UNSET_MEANS_DEFAULT] = Field(default=None, examples=[True])
    """Keep a replica of every shard on another node."""

    sharding: Annotated[bool | None, UNSET_MEANS_DEFAULT] = Field(default=None, examples=[False])
    """Split the data across several shards. When omitted, shards_count above 1 or shard_key_regex turn it
    on; false is refused together with either of them."""

    shards_count: int | None = Field(default=None, ge=1, examples=[1])
    """The number of primary shards, up to redis_rules.shards_count_max of the service config. Above 1
    turns sharding on; 1 neither turns it on nor off. When omitted or null, a sharded database gets the
    service's configured shards count for the target, and a database without sharding gets 1."""

    shard_key_regex: list[ShardKeyRegex] | None = Field(
        default=None, min_length=1, examples=[[{"regex": ".*\\{(?<tag>.*)\\}.*"}, {"regex": "(?<tag>.*)"}]]
    )
    """How a key picks its shard, first match wins. Sending it turns sharding on. When the database is
    sharded and this is omitted, the service's configured rules apply."""

    data_persistence: Annotated[DataPersistence | None, UNSET_MEANS_DEFAULT] = Field(
        default=None, examples=["aof"]
    )
    """How the data survives a restart: not at all, periodic snapshots, or an append-only file of every
    write."""

    aof_policy: Annotated[
        Literal["appendfsync-every-sec", "appendfsync-always"] | None, UNSET_MEANS_DEFAULT
    ] = Field(default=None, examples=["appendfsync-every-sec"])
    """Sent only together with data_persistence aof: write to disk every second, or on every write."""

    snapshot_policy: Annotated[list[SnapshotRule] | None, UNSET_MEANS_DEFAULT] = Field(
        default=None, examples=[[{"secs": 3600, "writes": 1}]]
    )
    """Sent only together with data_persistence snapshot: take a snapshot when any rule matches."""

    eviction_policy: Annotated[EvictionPolicy | None, UNSET_MEANS_DEFAULT] = Field(
        default=None, examples=["volatile-lru"]
    )
    """Which keys are removed when the database is full; noeviction refuses writes instead."""

    shards_placement: Annotated[Literal["dense", "sparse"] | None, UNSET_MEANS_DEFAULT] = Field(
        default=None, examples=["dense"]
    )
    """dense: shards on as few nodes as possible. sparse: spread across the nodes."""

    proxy_policy: Annotated[
        Literal["single", "all-master-shards", "all-nodes"] | None, UNSET_MEANS_DEFAULT
    ] = Field(default=None, examples=["all-master-shards"])
    """Which nodes serve the database endpoint."""

    slave_ha: Annotated[bool | None, UNSET_MEANS_DEFAULT] = Field(default=None, examples=[True])
    """Move a replica to a healthy node when its node fails."""

    @model_validator(mode="after")
    def reject_sharding_settings_with_sharding_off(self) -> Self:
        if contradicts_sharding_off(
            sharding=self.sharding, shard_key_regex=self.shard_key_regex, shards_count=self.shards_count
        ):
            raise ValueError(SHARDING_OFF_CONTRADICTION)
        return self

    @model_validator(mode="after")
    def reject_persistence_settings_of_another_mode(self) -> Self:
        for field, mode in PERSISTENCE_MODE_BY_FIELD.items():
            if getattr(self, field) is not None and self.data_persistence != mode:
                raise ValueError(f"{field} is sent only together with data_persistence {mode}")
        return self


class NewDatabase(NamedSpec, DatabaseOptions):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    name: str = Field(examples=["orders"])
    """The database name. Letters, digits and '-' (not first or last), up to the configured length. A name
    that breaks these rules is refused at once with invalid_name. A name already taken on the cluster ends
    the operation as rejected with name_taken."""

    memory_size: PositiveInt = Field(examples=[1073741824])
    """The memory limit of the database, in bytes."""


def contradicts_sharding_off(*, sharding: object, shard_key_regex: object, shards_count: object) -> bool:
    return sharding is False and holds_sharding_only_values(
        shard_key_regex=shard_key_regex, shards_count=shards_count
    )


def holds_sharding_only_values(*, shard_key_regex: object, shards_count: object) -> bool:
    return bool(shard_key_regex) or (isinstance(shards_count, int) and shards_count > SINGLE_SHARD)
