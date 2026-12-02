from typing import ClassVar

from pydantic import BaseModel, ConfigDict, TypeAdapter

from redis_enterprise_services.cluster.bodies import parse_cluster_body
from redis_enterprise_services.consts.cluster_api import ROLE_UIDS_FIELD
from redis_enterprise_services.dtos.cluster.cluster_objects import ClusterObject
from redis_enterprise_services.resources.acl_rule_body import acl_rule_of
from redis_enterprise_services.resources.models import NewAcl, NewRole, NewUser
from redis_enterprise_services.resources.resource_kind import ResourceKind
from redis_enterprise_services.steps.cluster_resources import ClusterResources

ROLE_UIDS_ADAPTER: TypeAdapter[list[int]] = TypeAdapter(type=list[int])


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

    def read(self, *, cluster: ClusterResources, uids: PermissionUids) -> ClusterPermission:
        user: ClusterObject = cluster.of_kind(kind=self._users).read_created(uid=uids.user_uid)
        role: ClusterObject = cluster.of_kind(kind=self._roles).read_created(uid=uids.role_uid)
        acl: ClusterObject = cluster.of_kind(kind=self._acls).read_created(uid=uids.acl_uid)
        return ClusterPermission(
            user_uid=user.uid,
            user_name=user.name,
            user_role_uids=parse_cluster_body(
                body=user.fields.get(ROLE_UIDS_FIELD),
                adapter=ROLE_UIDS_ADAPTER,
                message_prefix=f"user {user.uid}, unreadable {ROLE_UIDS_FIELD}",
            ),
            role_uid=role.uid,
            role_name=role.name,
            acl_uid=acl.uid,
            acl_rule=acl_rule_of(acl=acl),
        )
