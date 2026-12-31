from operator import is_none

from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.tree_check.tree_findings import TreeFindings


def check_acl_name(
    *, findings: TreeFindings, cluster_url: str, uid: int, expected_name: str, held_name: str | None
) -> None:
    if is_none(held_name):
        findings.missing(
            cluster_url=cluster_url, resource_type=ClusterResourceKind.ACL, uid=uid, name=expected_name
        )
    elif held_name != expected_name:
        findings.mismatch(
            cluster_url=cluster_url, resource_type=ClusterResourceKind.ACL, uid=uid, name=held_name
        )
