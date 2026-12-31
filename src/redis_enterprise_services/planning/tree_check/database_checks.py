from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource
from redis_enterprise_services.dtos.cluster.stored_objects import StoredDatabase
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.models.role_permission import RolePermission
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree
from redis_enterprise_services.planning.tree_check.tree_findings import TreeFindings


class CrdbPresence(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    guid: str | None
    is_gone: bool


NOT_IN_A_CRDB: CrdbPresence = CrdbPresence(guid=None, is_gone=False)


def report_missing_database(
    *, findings: TreeFindings, cluster_url: str, tree: DatabaseTree, crdb_presence: CrdbPresence
) -> None:
    if crdb_presence.guid and not crdb_presence.is_gone:
        findings.local_database_missing(cluster_url=cluster_url, uid=tree.db_uid, name=tree.name)
        return
    findings.missing(
        cluster_url=cluster_url,
        resource_type=ClusterResourceKind.DATABASE,
        uid=tree.db_uid,
        name=tree.name,
    )


def check_present_database(
    *,
    findings: TreeFindings,
    cluster_url: str,
    tree: DatabaseTree,
    database: CreatedResource[StoredDatabase],
    crdb_presence: CrdbPresence,
) -> None:
    if crdb_presence.is_gone:
        findings.mismatch(
            cluster_url=cluster_url,
            resource_type=ClusterResourceKind.DATABASE,
            uid=tree.db_uid,
            name=database.name,
        )
        return
    check_database(
        findings=findings,
        cluster_url=cluster_url,
        tree=tree,
        database=database.fields,
        crdb_guid=crdb_presence.guid,
    )


def check_database(
    *,
    findings: TreeFindings,
    cluster_url: str,
    tree: DatabaseTree,
    database: StoredDatabase,
    crdb_guid: str | None,
) -> None:
    permissions: list[RolePermission] = database.roles_permissions or []
    check_database_identity(
        findings=findings, cluster_url=cluster_url, tree=tree, database=database, crdb_guid=crdb_guid
    )
    report_foreign_permissions(findings=findings, cluster_url=cluster_url, tree=tree, permissions=permissions)
    report_missing_permissions(
        findings=findings, cluster_url=cluster_url, tree=tree, database=database, permissions=permissions
    )


def check_database_identity(
    *,
    findings: TreeFindings,
    cluster_url: str,
    tree: DatabaseTree,
    database: StoredDatabase,
    crdb_guid: str | None,
) -> None:
    if database.name != tree.name or not has_expected_crdb(database=database, crdb_guid=crdb_guid):
        findings.mismatch(
            cluster_url=cluster_url,
            resource_type=ClusterResourceKind.DATABASE,
            uid=tree.db_uid,
            name=database.name,
        )


def has_expected_crdb(*, database: StoredDatabase, crdb_guid: str | None) -> bool:
    if not crdb_guid:
        return not database.crdt
    return database.crdt_guid == crdb_guid


def report_foreign_permissions(
    *, findings: TreeFindings, cluster_url: str, tree: DatabaseTree, permissions: list[RolePermission]
) -> None:
    expected: set[tuple[int, int]] = expected_permissions(tree=tree)
    for permission in permissions:
        if permission_pair(permission=permission) not in expected:
            findings.foreign(
                cluster_url=cluster_url, resource_type=ClusterResourceKind.ROLE, uid=permission.role_uid
            )
            findings.foreign(
                cluster_url=cluster_url, resource_type=ClusterResourceKind.ACL, uid=permission.redis_acl_uid
            )


def report_missing_permissions(
    *,
    findings: TreeFindings,
    cluster_url: str,
    tree: DatabaseTree,
    database: StoredDatabase,
    permissions: list[RolePermission],
) -> None:
    held: set[tuple[int, int]] = {permission_pair(permission=permission) for permission in permissions}
    for user in tree.permissions:
        if (user.role_uid, user.acl_uid) not in held:
            findings.mismatch(
                cluster_url=cluster_url,
                resource_type=ClusterResourceKind.DATABASE,
                uid=tree.db_uid,
                name=database.name,
            )


def permission_pair(*, permission: RolePermission) -> tuple[int, int]:
    return (permission.role_uid, permission.redis_acl_uid)


def expected_permissions(*, tree: DatabaseTree) -> set[tuple[int, int]]:
    return {(user.role_uid, user.acl_uid) for user in tree.permissions}
