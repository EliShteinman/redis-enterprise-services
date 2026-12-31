# The field docstrings below are the field descriptions in the OpenAPI contract.
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.models.database_values import ShardKeyRegex, SnapshotRule


class StoredDatabaseSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, use_attribute_docstrings=True, hide_input_in_errors=True
    )

    name: str = Field(examples=["orders"])
    """The database name."""

    memory_size: int = Field(examples=[1073741824])
    """The memory limit, in bytes."""

    version: str = Field(examples=["8.4.0"])
    """The full Redis version of the database."""

    replication: bool = Field(examples=[True])
    """Whether every shard has a replica on another node."""

    sharding: bool = Field(examples=[False])
    """Whether the data is split across several shards."""

    shards_count: int = Field(examples=[1])
    """The number of primary shards."""

    shard_key_regex: list[ShardKeyRegex] = Field(examples=[[]])
    """How a key picks its shard, first match wins. Empty when the database is not sharded."""

    data_persistence: str = Field(examples=["aof"])
    """How the data survives a restart: disabled, snapshot or aof."""

    aof_policy: str = Field(examples=["appendfsync-every-sec"])
    """How often the append-only file is written to disk. In effect only with data_persistence aof."""

    snapshot_policy: list[SnapshotRule] = Field(examples=[[]])
    """When a snapshot is taken. In effect only with data_persistence snapshot."""

    eviction_policy: str = Field(examples=["volatile-lru"])
    """Which keys are removed when the database is full."""

    shards_placement: str = Field(examples=["dense"])
    """Whether the shards sit on as few nodes as possible (dense) or are spread across them (sparse)."""

    proxy_policy: str = Field(examples=["all-master-shards"])
    """Which nodes serve the database endpoint."""

    slave_ha: bool = Field(examples=[False])
    """Whether a replica moves to a healthy node when its node fails."""
