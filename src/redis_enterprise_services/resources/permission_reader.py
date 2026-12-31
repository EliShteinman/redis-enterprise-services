from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.dtos.cluster.stored_objects import StoredAcl, StoredRole, StoredUser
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
        users: ResourceRepositoryOpener[NewUser, StoredUser],
        roles: ResourceRepositoryOpener[NewRole, StoredRole],
        acls: ResourceRepositoryOpener[NewAcl, StoredAcl],
    ) -> None:
        self._users: ResourceRepositoryOpener[NewUser, StoredUser] = users
        self._roles: ResourceRepositoryOpener[NewRole, StoredRole] = roles
        self._acls: ResourceRepositoryOpener[NewAcl, StoredAcl] = acls

    def read(self, *, address: ClusterAddress, uids: PermissionUids) -> ClusterPermission:
        user: StoredUser = self._users.open(address=address).read(uid=uids.user_uid).fields
        role: StoredRole = self._roles.open(address=address).read(uid=uids.role_uid).fields
        acl: StoredAcl = self._acls.open(address=address).read(uid=uids.acl_uid).fields
        return ClusterPermission(
            user_uid=user.uid,
            user_name=user.name,
            user_role_uids=role_uids_of(user=user),
            role_uid=role.uid,
            role_name=role.name,
            acl_uid=acl.uid,
            acl_rule=acl_rule_of(acl=acl),
        )
