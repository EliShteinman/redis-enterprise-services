from pydantic import BaseModel

from redis_enterprise_services.exceptions.cluster import ValuesNotHeldError
from redis_enterprise_services.resources.permission_reader import ClusterPermission, PermissionUids


class WantedPermission(PermissionUids):
    acl_rule: str


class ReadPermission(BaseModel):
    user_uid: int
    user_name: str
    role_uid: int
    role_name: str
    acl_uid: int
    acl_rule: str


def held_as_wanted(*, wanted: WantedPermission, read: ClusterPermission) -> ReadPermission:
    if read.acl_rule != wanted.acl_rule:
        raise ValuesNotHeldError(message=f"ACL {read.acl_uid} does not hold the rule that was set")
    if wanted.role_uid not in read.user_role_uids:
        raise ValuesNotHeldError(message=f"user {read.user_name} does not hold its role {read.role_uid}")
    return ReadPermission.model_validate(obj=read.model_dump(exclude={"user_role_uids"}))
