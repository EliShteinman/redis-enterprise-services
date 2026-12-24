from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.models.database_values import ShardKeyRegex, SnapshotRule
from redis_enterprise_services.models.role_permission import RolePermission


class DatabaseEndpoint(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, hide_input_in_errors=True)

    dns_name: str | None = None
    port: int | None = None
    addr: list[str] | None = None


class DatabaseFields(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, hide_input_in_errors=True)

    uid: int | None = None
    name: str | None = None
    status: str | None = None
    endpoints: list[DatabaseEndpoint] | None = None
    roles_permissions: list[RolePermission] | None = None
    memory_size: int | None = None
    version: str | None = None
    replication: bool | None = None
    sharding: bool | None = None
    shards_count: int | None = None
    shard_key_regex: list[ShardKeyRegex] | None = None
    data_persistence: str | None = None
    aof_policy: str | None = None
    snapshot_policy: list[SnapshotRule] | None = None
    eviction_policy: str | None = None
    shards_placement: str | None = None
    proxy_policy: str | None = None
    slave_ha: bool | None = None
