from redis_enterprise_services.dtos.cluster.stored_objects import StoredDatabase
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.models.role_permission import RolePermission
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree
from redis_enterprise_services.planning.tree_findings import TreeFindings


def check_database(*, findings: TreeFindings, tree: DatabaseTree, database: StoredDatabase) -> None:
    permissions: list[RolePermission] = database.roles_permissions or []
    check_database_identity(findings=findings, tree=tree, database=database)
    report_foreign_permissions(findings=findings, tree=tree, permissions=permissions)
    report_missing_permissions(findings=findings, tree=tree, database=database, permissions=permissions)


def check_database_identity(*, findings: TreeFindings, tree: DatabaseTree, database: StoredDatabase) -> None:
    if database.name != tree.name or database.crdt:
        findings.mismatch(resource_type=ClusterResourceKind.DATABASE, uid=tree.db_uid, name=database.name)


def report_foreign_permissions(
    *, findings: TreeFindings, tree: DatabaseTree, permissions: list[RolePermission]
) -> None:
    expected: set[tuple[int, int]] = expected_permissions(tree=tree)
    for permission in permissions:
        if permission_pair(permission=permission) not in expected:
            findings.foreign(resource_type=ClusterResourceKind.ROLE, uid=permission.role_uid)
            findings.foreign(resource_type=ClusterResourceKind.ACL, uid=permission.redis_acl_uid)


def report_missing_permissions(
    *, findings: TreeFindings, tree: DatabaseTree, database: StoredDatabase, permissions: list[RolePermission]
) -> None:
    held: set[tuple[int, int]] = {permission_pair(permission=permission) for permission in permissions}
    if expected_permissions(tree=tree) - held:
        findings.mismatch(resource_type=ClusterResourceKind.DATABASE, uid=tree.db_uid, name=database.name)


def permission_pair(*, permission: RolePermission) -> tuple[int, int]:
    return (permission.role_uid, permission.redis_acl_uid)


def expected_permissions(*, tree: DatabaseTree) -> set[tuple[int, int]]:
    return {(user.role_uid, user.acl_uid) for user in tree.permissions}
