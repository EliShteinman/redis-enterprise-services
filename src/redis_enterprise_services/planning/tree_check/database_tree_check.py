from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue, TypeAdapter

from redis_enterprise_services.cluster.bodies import parse_cluster_body
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.rejection_kind import none_if_not_found
from redis_enterprise_services.consts.cluster_api import (
    CRDT_FIELD,
    CRDT_GUID_FIELD,
    RESOURCES_FIELD,
    ROLE_UIDS_FIELD,
    ROLES_PERMISSIONS_FIELD,
)
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.cluster_objects import ClusterObject
from redis_enterprise_services.dtos.cluster.role_creation_body import RoleDatabaseScope
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.exceptions.base import (
    RedisEnterpriseServicesError,
    add_cluster_url_unless_known,
)
from redis_enterprise_services.planning.role_permissions import RolePermission
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, UserTree
from redis_enterprise_services.planning.tree_check.tree_findings import TreeFindings
from redis_enterprise_services.planning.user_resources import UserResourceNaming
from redis_enterprise_services.resources.models import NewAcl, NewRole, NewUser
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener

ROLE_PERMISSIONS_ADAPTER: TypeAdapter[list[RolePermission]] = TypeAdapter(
    type=list[RolePermission], config=ConfigDict(hide_input_in_errors=True)
)


class CrdbPresence(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    guid: str | None
    is_gone: bool


NOT_IN_A_CRDB: CrdbPresence = CrdbPresence(guid=None, is_gone=False)


class DatabaseTreeCheck:
    def __init__(
        self,
        *,
        databases: ResourceRepositoryOpener[DatabaseToCreate],
        acls: ResourceRepositoryOpener[NewAcl],
        roles: ResourceRepositoryOpener[NewRole],
        users: ResourceRepositoryOpener[NewUser],
        resource_naming: UserResourceNaming,
    ) -> None:
        self._databases: ResourceRepositoryOpener[DatabaseToCreate] = databases
        self._acls: ResourceRepositoryOpener[NewAcl] = acls
        self._roles: ResourceRepositoryOpener[NewRole] = roles
        self._users: ResourceRepositoryOpener[NewUser] = users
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
        database: ClusterObject | None = none_if_not_found(
            call=lambda: self._databases.open(address=address).read(uid=tree.db_uid)
        )
        if not database:
            report_missing_database(
                findings=findings, cluster_url=cluster_url, tree=tree, crdb_presence=crdb_presence
            )
            return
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
            database=database,
            crdb_guid=crdb_presence.guid,
        )

    def _check_other_databases(
        self, *, findings: TreeFindings, address: ClusterAddress, tree: DatabaseTree
    ) -> None:
        our_roles: set[int] = {user.role_uid for user in tree.permissions}
        our_acls: set[int] = {user.acl_uid for user in tree.permissions}
        for database in self._databases.open(address=address).list_objects():
            if database.uid == tree.db_uid:
                continue
            for permission in permissions_of(database=database):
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
        role: ClusterObject | None = none_if_not_found(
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
        check_role(findings=findings, cluster_url=address.api_url, tree=tree, user=user, role=role)

    def _check_acl(
        self, *, findings: TreeFindings, address: ClusterAddress, tree: DatabaseTree, user: UserTree
    ) -> None:
        acl: ClusterObject | None = none_if_not_found(
            call=lambda: self._acls.open(address=address).read(uid=user.acl_uid)
        )
        expected_name: str = self._resource_naming.acl_name(database_name=tree.name, user_name=user.user_name)
        if not acl:
            findings.missing(
                cluster_url=address.api_url,
                resource_type=ClusterResourceKind.ACL,
                uid=user.acl_uid,
                name=expected_name,
            )
        elif acl.name != expected_name:
            findings.mismatch(
                cluster_url=address.api_url,
                resource_type=ClusterResourceKind.ACL,
                uid=user.acl_uid,
                name=acl.name,
            )

    def _check_users(self, *, findings: TreeFindings, address: ClusterAddress, tree: DatabaseTree) -> None:
        cluster_url: str = address.api_url
        listed_users: list[ClusterObject] = self._users.open(address=address).list_objects()
        report_foreign_users(findings=findings, cluster_url=cluster_url, tree=tree, listed_users=listed_users)
        report_mismatched_users(
            findings=findings, cluster_url=cluster_url, tree=tree, listed_users=listed_users
        )
        report_missing_users(findings=findings, cluster_url=cluster_url, tree=tree, listed_users=listed_users)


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


def report_foreign_users(
    *, findings: TreeFindings, cluster_url: str, tree: DatabaseTree, listed_users: list[ClusterObject]
) -> None:
    our_user_uids: set[int] = {user.user_uid for user in tree.permissions}
    our_roles: set[int] = {user.role_uid for user in tree.permissions}
    for listed in listed_users:
        if listed.uid not in our_user_uids and held_role_uids(user=listed) & our_roles:
            findings.foreign(
                cluster_url=cluster_url,
                resource_type=ClusterResourceKind.USER,
                uid=listed.uid,
                name=listed.name,
            )


def report_mismatched_users(
    *, findings: TreeFindings, cluster_url: str, tree: DatabaseTree, listed_users: list[ClusterObject]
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


def user_differs(*, listed: ClusterObject, ours: UserTree) -> bool:
    return listed.name != ours.user_name or held_role_uids(user=listed) != {ours.role_uid}


def report_missing_users(
    *, findings: TreeFindings, cluster_url: str, tree: DatabaseTree, listed_users: list[ClusterObject]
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
    database: ClusterObject,
    crdb_guid: str | None,
) -> None:
    permissions: list[RolePermission] = permissions_of(database=database)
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
    database: ClusterObject,
    crdb_guid: str | None,
) -> None:
    if database.name != tree.name or not has_expected_crdb(database=database, crdb_guid=crdb_guid):
        findings.mismatch(
            cluster_url=cluster_url,
            resource_type=ClusterResourceKind.DATABASE,
            uid=tree.db_uid,
            name=database.name,
        )


def has_expected_crdb(*, database: ClusterObject, crdb_guid: str | None) -> bool:
    if not crdb_guid:
        return database.fields.get(CRDT_FIELD) is not True
    return database.fields.get(CRDT_GUID_FIELD) == crdb_guid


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
    database: ClusterObject,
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
    *, findings: TreeFindings, cluster_url: str, tree: DatabaseTree, user: UserTree, role: ClusterObject
) -> None:
    if role.name != user.role_name:
        findings.mismatch(
            cluster_url=cluster_url,
            resource_type=ClusterResourceKind.ROLE,
            uid=user.role_uid,
            name=role.name,
        )
    if role.fields.get(RESOURCES_FIELD) != database_scopes(uids=[str(tree.db_uid)]):
        findings.foreign(
            cluster_url=cluster_url,
            resource_type=ClusterResourceKind.ROLE,
            uid=user.role_uid,
            name=role.name,
        )


def held_role_uids(*, user: ClusterObject) -> set[int]:
    role_uids: JsonValue = user.fields.get(ROLE_UIDS_FIELD)
    if not isinstance(role_uids, list):
        return set()
    return {uid for uid in role_uids if isinstance(uid, int)}


def database_scopes(*, uids: list[str]) -> JsonValue:
    return [RoleDatabaseScope(database_uids=uids).model_dump(mode="json", by_alias=True)]


def permissions_of(*, database: ClusterObject) -> list[RolePermission]:
    return permissions_in(fields=database.fields, subject=f"database {database.uid}")


def permissions_in(*, fields: dict[str, JsonValue], subject: str) -> list[RolePermission]:
    if ROLES_PERMISSIONS_FIELD not in fields:
        return []
    return parse_cluster_body(
        body=fields.get(ROLES_PERMISSIONS_FIELD),
        adapter=ROLE_PERMISSIONS_ADAPTER,
        message_prefix=f"{subject}, unreadable {ROLES_PERMISSIONS_FIELD}",
    )


def expected_permissions(*, tree: DatabaseTree) -> set[tuple[int, int]]:
    return {(user.role_uid, user.acl_uid) for user in tree.permissions}
