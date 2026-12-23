# The field docstrings below are the field descriptions in the OpenAPI contract.
from operator import is_not_none
from typing import ClassVar, Self

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator

from redis_enterprise_services.consts.redis_rules import SHARDS_COUNT_MAX
from redis_enterprise_services.databases.new_database import PERSISTENCE_MODE_BY_FIELD
from redis_enterprise_services.models.database_values import (
    AofPolicy,
    DataPersistence,
    EvictionPolicy,
    ProxyPolicy,
    ShardsPlacement,
    SnapshotRule,
)


class DatabaseChanges(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid", frozen=True, use_attribute_docstrings=True
    )

    memory_size: PositiveInt | None = Field(default=None, examples=[2147483648])
    """The new memory limit of the database, in bytes, up to the configured limit."""

    replication: bool | None = Field(default=None, examples=[True])
    """Keep a replica of every shard on another node."""

    shards_count: int | None = Field(default=None, ge=1, le=SHARDS_COUNT_MAX, examples=[4])
    """The new number of primary shards, up to the configured limit: a multiple of the current count, above
    it. A database without sharding becomes sharded. It cannot be undone, so it changes last, after every
    other field."""

    data_persistence: DataPersistence | None = Field(default=None, examples=["aof"])
    """How the data survives a restart. When aof_policy or snapshot_policy of the new mode is not sent, the
    service's configured value for the target is set with it."""

    aof_policy: AofPolicy | None = Field(default=None, examples=["appendfsync-every-sec"])
    """Only for a database in data_persistence aof, or together with data_persistence aof."""

    snapshot_policy: list[SnapshotRule] | None = Field(default=None, examples=[[{"secs": 3600, "writes": 1}]])
    """Only for a database in data_persistence snapshot, or together with data_persistence snapshot."""

    eviction_policy: EvictionPolicy | None = Field(default=None, examples=["allkeys-lru"])
    """Which keys are removed when the database is full; noeviction refuses writes instead."""

    shards_placement: ShardsPlacement | None = Field(default=None, examples=["sparse"])
    """dense: shards on as few nodes as possible. sparse: spread across the nodes."""

    proxy_policy: ProxyPolicy | None = Field(default=None, examples=["all-master-shards"])
    """Which nodes serve the database endpoint."""

    slave_ha: bool | None = Field(default=None, examples=[True])
    """Move a replica to a healthy node when its node fails."""

    @model_validator(mode="after")
    def reject_no_change(self) -> Self:
        if not self.requested_fields:
            raise ValueError("changes holds at least one field")
        return self

    @model_validator(mode="after")
    def reject_persistence_settings_of_another_mode(self) -> Self:
        for field, mode in PERSISTENCE_MODE_BY_FIELD.items():
            if self.data_persistence and self.data_persistence != mode and is_not_none(getattr(self, field)):
                raise ValueError(f"{field} is sent only together with data_persistence {mode}")
        return self

    @property
    def requested_fields(self) -> list[str]:
        return [name for name, value in self if is_not_none(value)]
