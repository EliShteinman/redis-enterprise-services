from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.dtos.cluster.cluster_objects import ClusterObject
from redis_enterprise_services.resources.cluster_object_fields import acl_rule_of, role_uids_of
from redis_enterprise_services.resources.models import NamedSpec, NewAcl, NewRole, NewUser
from redis_enterprise_services.resources.resource_kind import ResourceKind
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository


class PermissionUids(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    user_uid: int
    role_uid: int
    acl_uid: int


class ClusterPermission(BaseModel):
    user_uid: int
    user_name: str
    user_role_uids: list[int]
    role_uid: int
    role_name: str
    acl_uid: int
    acl_rule: str


class PermissionReader:
    def __init__(
        self,
        *,
        users: ResourceKind[NewUser],
        roles: ResourceKind[NewRole],
        acls: ResourceKind[NewAcl],
    ) -> None:
        self._users: ResourceKind[NewUser] = users
        self._roles: ResourceKind[NewRole] = roles
        self._acls: ResourceKind[NewAcl] = acls

    def read(self, *, connection: ClusterConnection, uids: PermissionUids) -> ClusterPermission:
        user: ClusterObject = read_on(connection=connection, kind=self._users, uid=uids.user_uid)
        role: ClusterObject = read_on(connection=connection, kind=self._roles, uid=uids.role_uid)
        acl: ClusterObject = read_on(connection=connection, kind=self._acls, uid=uids.acl_uid)
        return ClusterPermission(
            user_uid=user.uid,
            user_name=user.name,
            user_role_uids=role_uids_of(user=user),
            role_uid=role.uid,
            role_name=role.name,
            acl_uid=acl.uid,
            acl_rule=acl_rule_of(acl=acl),
        )


def read_on[TSpec: NamedSpec](
    *, connection: ClusterConnection, kind: ResourceKind[TSpec], uid: int
) -> ClusterObject:
    return RestResourceRepository(connection=connection, kind=kind).read_created(uid=uid)
