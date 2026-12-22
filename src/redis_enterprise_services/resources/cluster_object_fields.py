from operator import is_none

from redis_enterprise_services.dtos.cluster.stored_objects import StoredAcl, StoredUser
from redis_enterprise_services.exceptions.cluster import UnreadableClusterResponseError


def acl_rule_of(*, acl: StoredAcl) -> str:
    if is_none(acl.acl):
        raise UnreadableClusterResponseError(message=f"ACL {acl.uid} came back without a rule")
    return acl.acl


def role_uids_of(*, user: StoredUser) -> list[int]:
    if is_none(user.role_uids):
        raise UnreadableClusterResponseError(message=f"user {user.uid} came back without its roles")
    return user.role_uids
