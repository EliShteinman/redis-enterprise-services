from operator import attrgetter, is_not_none
from typing import ClassVar, Self

from pydantic import BaseModel, ConfigDict, Field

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
    redis_version: str | None = None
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
    authentication_redis_pass: str | None = Field(default=None, repr=False)

    def filled_field_names(self) -> list[str]:
        return [name for name, value in self if is_not_none(value)]

    def with_only_fields(self, *, names: list[str]) -> DatabaseFields:
        return DatabaseFields.model_validate(obj=self.model_dump(include=set(names)))

    def completed_by(self, *, other: DatabaseFields) -> DatabaseFields:
        return other.model_copy(update={name: getattr(self, name) for name in self.filled_field_names()})

    def without(self, *, names: list[str]) -> Self:
        return self.model_copy(update=dict.fromkeys(names))

    def with_missing_permissions_as_empty(self) -> DatabaseFields:
        return self.model_copy(update={"roles_permissions": self.roles_permissions or []})

    def with_sorted_permissions(self) -> DatabaseFields:
        if not self.roles_permissions:
            return self
        ordered: list[RolePermission] = sorted(
            self.roles_permissions, key=attrgetter("role_uid", "redis_acl_uid")
        )
        return self.model_copy(update={"roles_permissions": ordered})
