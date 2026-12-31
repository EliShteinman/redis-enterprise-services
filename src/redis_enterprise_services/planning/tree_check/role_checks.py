from redis_enterprise_services.consts.resource_apis import ROLE_DATABASE_RESOURCE_TYPE
from redis_enterprise_services.dtos.cluster.stored_objects import StoredRole, StoredRoleScope
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, UserTree
from redis_enterprise_services.planning.tree_check.tree_findings import TreeFindings


def check_role(
    *, findings: TreeFindings, cluster_url: str, tree: DatabaseTree, user: UserTree, role: StoredRole
) -> None:
    if role.name != user.role_name:
        findings.mismatch(
            cluster_url=cluster_url,
            resource_type=ClusterResourceKind.ROLE,
            uid=user.role_uid,
            name=role.name,
        )
    if role.resources != [StoredRoleScope(type=ROLE_DATABASE_RESOURCE_TYPE, uids=[str(tree.db_uid)])]:
        findings.foreign(
            cluster_url=cluster_url,
            resource_type=ClusterResourceKind.ROLE,
            uid=user.role_uid,
            name=role.name,
        )
