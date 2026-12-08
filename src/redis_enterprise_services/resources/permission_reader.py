from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.dtos.cluster.cluster_objects import ClusterObject
from redis_enterprise_services.resources.cluster_object_fields import acl_rule_of, role_uids_of
from redis_enterprise_services.resources.models import NewAcl, NewRole, NewUser
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener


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
        users: ResourceRepositoryOpener[NewUser],
        roles: ResourceRepositoryOpener[NewRole],
        acls: ResourceRepositoryOpener[NewAcl],
    ) -> None:
        self._users: ResourceRepositoryOpener[NewUser] = users
        self._roles: ResourceRepositoryOpener[NewRole] = roles
        self._acls: ResourceRepositoryOpener[NewAcl] = acls

    def read(self, *, address: ClusterAddress, uids: PermissionUids) -> ClusterPermission:
        user: ClusterObject = self._users.open(address=address).read(uid=uids.user_uid)
        role: ClusterObject = self._roles.open(address=address).read(uid=uids.role_uid)
        acl: ClusterObject = self._acls.open(address=address).read(uid=uids.acl_uid)
        return ClusterPermission(
            user_uid=user.uid,
            user_name=user.name,
            user_role_uids=role_uids_of(user=user),
            role_uid=role.uid,
            role_name=role.name,
            acl_uid=acl.uid,
            acl_rule=acl_rule_of(acl=acl),
        )
