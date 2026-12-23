# The field docstrings below are the field descriptions in the OpenAPI contract.
from operator import is_none
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.models.database_values import ShardKeyRegex, SnapshotRule


class StoredTagResult(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        use_attribute_docstrings=True, validate_by_name=True, validate_by_alias=True, serialize_by_alias=True
    )

    key: str = Field(examples=["team"])
    """The tag key."""

    value: str = Field(examples=["payments"])
    """The tag value."""

    is_system: bool | None = Field(default=None, alias="isSystem", exclude_if=is_none, examples=[False])
    """Set by the cluster: whether the tag is one of its own."""


class DatabaseModuleResult(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    module_name: str = Field(examples=["search"])
    """The module name."""

    module_args: str | None = Field(default=None, exclude_if=is_none, examples=[""])
    """The arguments the module runs with."""

    module_id: str | None = Field(default=None, exclude_if=is_none)
    """The id of the module on the cluster, when it reports one."""

    semantic_version: str | None = Field(default=None, exclude_if=is_none, examples=["8.4.0"])
    """The module version, when the cluster reports one."""


class CrdbDatabaseConfigResult(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    name: str = Field(examples=["orders"])
    """The database name."""

    memory_size: int = Field(examples=[1073741824])
    """The memory limit, in bytes."""

    version: str | None = Field(default=None, exclude_if=is_none, examples=["8.4"])
    """The Redis version the CRDB was created with."""

    replication: bool | None = Field(default=None, exclude_if=is_none, examples=[True])
    """Whether every shard has a replica on another node."""

    sharding: bool | None = Field(default=None, exclude_if=is_none, examples=[False])
    """Whether the data is split across several shards."""

    shards_count: int | None = Field(default=None, exclude_if=is_none, examples=[1])
    """The number of primary shards on each cluster."""

    shard_key_regex: list[ShardKeyRegex] | None = Field(default=None, exclude_if=is_none)
    """How a key picks its shard, first match wins."""

    data_persistence: str | None = Field(default=None, exclude_if=is_none, examples=["aof"])
    """How the data survives a restart: disabled, snapshot or aof."""

    aof_policy: str | None = Field(default=None, exclude_if=is_none, examples=["appendfsync-every-sec"])
    """How often the append-only file is written to disk."""

    snapshot_policy: list[SnapshotRule] | None = Field(default=None, exclude_if=is_none)
    """When a snapshot is taken."""

    eviction_policy: str | None = Field(default=None, exclude_if=is_none, examples=["noeviction"])
    """Which keys are removed when the database is full."""

    shards_placement: str | None = Field(default=None, exclude_if=is_none, examples=["dense"])
    """Whether the shards sit on as few nodes as possible (dense) or are spread across them (sparse)."""

    proxy_policy: str | None = Field(default=None, exclude_if=is_none, examples=["all-master-shards"])
    """Which nodes serve the database endpoint."""

    slave_ha: bool | None = Field(default=None, exclude_if=is_none, examples=[False])
    """Whether a replica moves to a healthy node when its node fails."""

    default_user: bool | None = Field(default=None, exclude_if=is_none, examples=[True])
    """Whether the default user can connect."""

    tags: list[StoredTagResult] | None = Field(default=None, exclude_if=is_none)
    """The tags of the database."""

    port: int | None = Field(default=None, exclude_if=is_none, examples=[12000])
    """The port on every cluster, chosen by the cluster."""

    tls_mode: str | None = Field(default=None, exclude_if=is_none, examples=["disabled"])
    """Whether clients connect with TLS, set by the cluster."""

    module_list: list[DatabaseModuleResult] | None = Field(default=None, exclude_if=is_none)
    """The modules of the database, set by the cluster."""
