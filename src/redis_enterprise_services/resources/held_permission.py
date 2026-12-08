from operator import is_not_none

from redis_enterprise_services.dtos.steps.permissions_snapshot import ReadPermission
from redis_enterprise_services.exceptions.cluster import ValuesNotHeldError
from redis_enterprise_services.resources.permission_reader import ClusterPermission, PermissionUids


class WantedPermission(PermissionUids):
    acl_rule: str | None


def held_as_wanted(*, wanted: WantedPermission, read: ClusterPermission) -> ReadPermission:
    if is_not_none(wanted.acl_rule) and read.acl_rule != wanted.acl_rule:
        raise ValuesNotHeldError(message=f"ACL {read.acl_uid} does not hold the rule that was set")
    if wanted.role_uid not in read.user_role_uids:
        raise ValuesNotHeldError(message=f"user {read.user_name} does not hold its role {read.role_uid}")
    return ReadPermission.model_validate(obj=read.model_dump(exclude={"user_role_uids"}))
