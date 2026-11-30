from typing import ClassVar

from pydantic import BaseModel, ConfigDict, TypeAdapter

from redis_enterprise_services.cluster.bodies import parse_cluster_body
from redis_enterprise_services.cluster.models import ClusterTarget
from redis_enterprise_services.config.redis_api.redis_api_settings import ClusterApiFields
from redis_enterprise_services.resources.models import AclRule, ClusterObject, NewAcl, NewRole, NewUser
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository

ACL_RULE_ADAPTER: TypeAdapter[AclRule] = TypeAdapter(type=AclRule)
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
        users: RestResourceRepository[NewUser],
        roles: RestResourceRepository[NewRole],
        acls: RestResourceRepository[NewAcl],
        fields: ClusterApiFields,
    ) -> None:
        self._users: RestResourceRepository[NewUser] = users
        self._roles: RestResourceRepository[NewRole] = roles
        self._acls: RestResourceRepository[NewAcl] = acls
        self._fields: ClusterApiFields = fields

    def read(self, *, target: ClusterTarget, uids: PermissionUids) -> ClusterPermission:
        user: ClusterObject = self._users.read_created(target=target, uid=uids.user_uid)
        role: ClusterObject = self._roles.read_created(target=target, uid=uids.role_uid)
        acl: ClusterObject = self._acls.read_created(target=target, uid=uids.acl_uid)
        return ClusterPermission(
            user_uid=user.uid,
            user_name=user.name,
            user_role_uids=parse_cluster_body(
                body=user.fields.get(self._fields.role_uids),
                adapter=ROLE_UIDS_ADAPTER,
                message_prefix=f"user {user.uid}, unreadable {self._fields.role_uids}",
            ),
            role_uid=role.uid,
            role_name=role.name,
            acl_uid=acl.uid,
            acl_rule=parse_cluster_body(
                body=acl.fields, adapter=ACL_RULE_ADAPTER, message_prefix=f"ACL {acl.uid}, unreadable rule"
            ).acl,
        )
