from operator import is_none
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.rejection_kind import none_if_not_found
from redis_enterprise_services.consts.resource_apis import ROLE_DATABASE_RESOURCE_TYPE
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource
from redis_enterprise_services.dtos.cluster.stored_objects import (
    StoredAcl,
    StoredDatabase,
    StoredRole,
    StoredRoleScope,
    StoredUser,
)
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.exceptions.base import (
    RedisEnterpriseServicesError,
    add_cluster_url_unless_known,
)
from redis_enterprise_services.models.role_permission import RolePermission
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, UserTree
from redis_enterprise_services.planning.tree_check.tree_findings import TreeFindings
from redis_enterprise_services.planning.user_resources import UserResourceNaming
from redis_enterprise_services.resources.models import NewAcl, NewRole, NewUser
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener


class CrdbPresence(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    guid: str | None
    is_gone: bool


NOT_IN_A_CRDB: CrdbPresence = CrdbPresence(guid=None, is_gone=False)


class DatabaseTreeCheck:
    def __init__(
        self,
        *,
        databases: ResourceRepositoryOpener[DatabaseToCreate, StoredDatabase],
        acls: ResourceRepositoryOpener[NewAcl, StoredAcl],
        roles: ResourceRepositoryOpener[NewRole, StoredRole],
        users: ResourceRepositoryOpener[NewUser, StoredUser],
        resource_naming: UserResourceNaming,
    ) -> None:
        self._databases: ResourceRepositoryOpener[DatabaseToCreate, StoredDatabase] = databases
        self._acls: ResourceRepositoryOpener[NewAcl, StoredAcl] = acls
        self._roles: ResourceRepositoryOpener[NewRole, StoredRole] = roles
        self._users: ResourceRepositoryOpener[NewUser, StoredUser] = users
        self._resource_naming: UserResourceNaming = resource_naming

    def ensure_exactly_the_tree(self, *, address: ClusterAddress, tree: DatabaseTree) -> None:
        findings: TreeFindings = TreeFindings(database_name=tree.name)
        self.collect(findings=findings, address=address, tree=tree, crdb_presence=NOT_IN_A_CRDB)
        findings.raise_if_any()

    def collect(
        self,
        *,
        findings: TreeFindings,
        address: ClusterAddress,
        tree: DatabaseTree,
        crdb_presence: CrdbPresence,
    ) -> None:
        try:
            self._check_every_object(
                findings=findings, address=address, tree=tree, crdb_presence=crdb_presence
            )
        except RedisEnterpriseServicesError as error:
            add_cluster_url_unless_known(error=error, cluster_url=address.api_url)
            raise

    def _check_every_object(
        self,
        *,
        findings: TreeFindings,
        address: ClusterAddress,
        tree: DatabaseTree,
        crdb_presence: CrdbPresence,
    ) -> None:
        self._check_database(findings=findings, address=address, tree=tree, crdb_presence=crdb_presence)
        self._check_other_databases(findings=findings, address=address, tree=tree)
        for user in tree.permissions:
            self._check_role(findings=findings, address=address, tree=tree, user=user)
            self._check_acl(findings=findings, address=address, tree=tree, user=user)
        self._check_users(findings=findings, address=address, tree=tree)

    def _check_database(
        self,
        *,
        findings: TreeFindings,
        address: ClusterAddress,
        tree: DatabaseTree,
        crdb_presence: CrdbPresence,
    ) -> None:
        cluster_url: str = address.api_url
        database: CreatedResource[StoredDatabase] | None = none_if_not_found(
            call=lambda: self._databases.open(address=address).read(uid=tree.db_uid)
        )
        if not database:
            report_missing_database(
                findings=findings, cluster_url=cluster_url, tree=tree, crdb_presence=crdb_presence
            )
            return
        check_present_database(
            findings=findings,
            cluster_url=cluster_url,
            tree=tree,
            database=database,
            crdb_presence=crdb_presence,
        )

    def _check_other_databases(
        self, *, findings: TreeFindings, address: ClusterAddress, tree: DatabaseTree
    ) -> None:
        our_roles: set[int] = {user.role_uid for user in tree.permissions}
        our_acls: set[int] = {user.acl_uid for user in tree.permissions}
        for database in self._databases.open(address=address).list_objects():
            if database.uid == tree.db_uid:
                continue
            for permission in database.roles_permissions or []:
                if permission.role_uid in our_roles or permission.redis_acl_uid in our_acls:
                    findings.foreign(
                        cluster_url=address.api_url,
                        resource_type=ClusterResourceKind.DATABASE,
                        uid=database.uid,
                        name=database.name,
                    )

    def _check_role(
        self, *, findings: TreeFindings, address: ClusterAddress, tree: DatabaseTree, user: UserTree
    ) -> None:
        role: CreatedResource[StoredRole] | None = none_if_not_found(
            call=lambda: self._roles.open(address=address).read(uid=user.role_uid)
        )
        if not role:
            findings.missing(
                cluster_url=address.api_url,
                resource_type=ClusterResourceKind.ROLE,
                uid=user.role_uid,
                name=user.role_name,
            )
            return
        check_role(findings=findings, cluster_url=address.api_url, tree=tree, user=user, role=role.fields)

    def _check_acl(
        self, *, findings: TreeFindings, address: ClusterAddress, tree: DatabaseTree, user: UserTree
    ) -> None:
        acl: CreatedResource[StoredAcl] | None = none_if_not_found(
            call=lambda: self._acls.open(address=address).read(uid=user.acl_uid)
        )
        expected_name: str = self._resource_naming.acl_name(database_name=tree.name, user_name=user.user_name)
        check_acl_name(
            findings=findings,
            cluster_url=address.api_url,
            uid=user.acl_uid,
            expected_name=expected_name,
            held_name=acl.name if acl else None,
        )

    def _check_users(self, *, findings: TreeFindings, address: ClusterAddress, tree: DatabaseTree) -> None:
        cluster_url: str = address.api_url
        listed_users: list[StoredUser] = self._users.open(address=address).list_objects()
        report_foreign_users(findings=findings, cluster_url=cluster_url, tree=tree, listed_users=listed_users)
        report_mismatched_users(
            findings=findings, cluster_url=cluster_url, tree=tree, listed_users=listed_users
        )
        report_missing_users(findings=findings, cluster_url=cluster_url, tree=tree, listed_users=listed_users)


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


def report_foreign_users(
    *, findings: TreeFindings, cluster_url: str, tree: DatabaseTree, listed_users: list[StoredUser]
) -> None:
    our_user_uids: set[int] = {user.user_uid for user in tree.permissions}
    our_roles: set[int] = {user.role_uid for user in tree.permissions}
    for listed in listed_users:
        if listed.uid not in our_user_uids and set(listed.role_uids or []) & our_roles:
            findings.foreign(
                cluster_url=cluster_url,
                resource_type=ClusterResourceKind.USER,
                uid=listed.uid,
                name=listed.name,
            )


def report_mismatched_users(
    *, findings: TreeFindings, cluster_url: str, tree: DatabaseTree, listed_users: list[StoredUser]
) -> None:
    ours_by_uid: dict[int, UserTree] = {user.user_uid: user for user in tree.permissions}
    for listed in listed_users:
        ours: UserTree | None = ours_by_uid.get(listed.uid)
        if ours and user_differs(listed=listed, ours=ours):
            findings.mismatch(
                cluster_url=cluster_url,
                resource_type=ClusterResourceKind.USER,
                uid=listed.uid,
                name=listed.name,
            )


def user_differs(*, listed: StoredUser, ours: UserTree) -> bool:
    return listed.name != ours.user_name or set(listed.role_uids or []) != {ours.role_uid}


def report_missing_users(
    *, findings: TreeFindings, cluster_url: str, tree: DatabaseTree, listed_users: list[StoredUser]
) -> None:
    listed_uids: set[int] = {listed.uid for listed in listed_users}
    for user in tree.permissions:
        if user.user_uid not in listed_uids:
            findings.missing(
                cluster_url=cluster_url,
                resource_type=ClusterResourceKind.USER,
                uid=user.user_uid,
                name=user.user_name,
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


def expected_permissions(*, tree: DatabaseTree) -> set[tuple[int, int]]:
    return {(user.role_uid, user.acl_uid) for user in tree.permissions}
