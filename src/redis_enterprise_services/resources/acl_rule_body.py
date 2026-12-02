from pydantic import TypeAdapter

from redis_enterprise_services.cluster.bodies import parse_cluster_body
from redis_enterprise_services.dtos.cluster.cluster_objects import AclRule, ClusterObject

ACL_RULE_ADAPTER: TypeAdapter[AclRule] = TypeAdapter(type=AclRule)


def acl_rule_of(*, acl: ClusterObject) -> str:
    return parse_cluster_body(
        body=acl.fields, adapter=ACL_RULE_ADAPTER, message_prefix=f"ACL {acl.uid}, unreadable rule"
    ).acl
