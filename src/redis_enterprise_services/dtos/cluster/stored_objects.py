from pydantic import BaseModel

from redis_enterprise_services.dtos.cluster.cluster_objects import NamedResource
from redis_enterprise_services.models.database_values import ShardKeyRegex, SnapshotRule
from redis_enterprise_services.models.role_permission import RolePermission


class StoredAcl(NamedResource, frozen=True):
    acl: str | None = None


class StoredRoleScope(BaseModel, frozen=True):
    type: str
    uids: list[str]


class StoredRole(NamedResource, frozen=True):
    management: str | None = None
    resources: list[StoredRoleScope] | None = None


class StoredUser(NamedResource, frozen=True):
    role_uids: list[int] | None = None


class StoredTag(BaseModel, frozen=True):
    key: str
    value: str


class StoredDatabase(NamedResource, frozen=True):
    status: str | None = None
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
    default_user: bool | None = None
    tags: list[StoredTag] | None = None
    crdt: bool | None = None
    crdt_guid: str | None = None
    roles_permissions: list[RolePermission] | None = None
