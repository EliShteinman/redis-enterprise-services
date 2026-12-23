from operator import is_none

from redis_enterprise_services.dtos.cluster.stored_objects import StoredAcl
from redis_enterprise_services.exceptions.cluster import UnreadableClusterResponseError


def acl_rule_of(*, acl: StoredAcl) -> str:
    if is_none(acl.acl):
        raise UnreadableClusterResponseError(message=f"ACL {acl.uid} came back without a rule")
    return acl.acl
