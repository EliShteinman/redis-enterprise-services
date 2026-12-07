from pydantic import ConfigDict, JsonValue, TypeAdapter

from redis_enterprise_services.cluster.bodies import parse_cluster_body
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.rejection_kind import none_if_not_found
from redis_enterprise_services.consts.cluster_api import (
    CRDT_FIELD,
    RESOURCES_FIELD,
    ROLE_UIDS_FIELD,
    ROLES_PERMISSIONS_FIELD,
)
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.cluster_objects import ClusterObject
from redis_enterprise_services.dtos.cluster.role_creation_body import RoleDatabaseScope
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.exceptions.base import ErrorResource
from redis_enterprise_services.exceptions.planning import (
    ForeignResourcesError,
    ResourceMismatchError,
    ResourceMissingError,
)
from redis_enterprise_services.planning.creation_steps import RolePermission
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, UserTree
from redis_enterprise_services.resources.models import NewAcl, NewRole, NewUser
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener

ROLE_PERMISSIONS_ADAPTER: TypeAdapter[list[RolePermission]] = TypeAdapter(
    type=list[RolePermission], config=ConfigDict(hide_input_in_errors=True)
)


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
        findings: TreeFindings = TreeFindings(cluster_url=address.api_url)
        self._check_database(findings=findings, address=address, tree=tree)
        self._check_other_databases(findings=findings, address=address, tree=tree)
        for user in tree.permissions:
            self._check_role(findings=findings, address=address, tree=tree, user=user)
            self._check_acl(findings=findings, address=address, tree=tree, user=user)
        self._check_users(findings=findings, address=address, tree=tree)
        findings.raise_if_any(database_name=tree.name)

    def _check_database(self, *, findings: TreeFindings, address: ClusterAddress, tree: DatabaseTree) -> None:
        database: ClusterObject | None = none_if_not_found(
            call=lambda: self._databases.open(address=address).read(uid=tree.db_uid)
        )
        if not database:
            findings.missing(resource_type=ClusterResourceKind.DATABASE, uid=tree.db_uid, name=tree.name)
            return
        check_database(findings=findings, tree=tree, database=database)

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
                        resource_type=ClusterResourceKind.DATABASE, uid=database.uid, name=database.name
                    )

    def _check_role(
        self, *, findings: TreeFindings, address: ClusterAddress, tree: DatabaseTree, user: UserTree
    ) -> None:
        role: ClusterObject | None = none_if_not_found(
            call=lambda: self._roles.open(address=address).read(uid=user.role_uid)
        )
        if not role:
            findings.missing(resource_type=ClusterResourceKind.ROLE, uid=user.role_uid, name=user.role_name)
            return
        check_role(findings=findings, tree=tree, user=user, role=role)

    def _check_acl(
        self, *, findings: TreeFindings, address: ClusterAddress, tree: DatabaseTree, user: UserTree
    ) -> None:
        acl: ClusterObject | None = none_if_not_found(
            call=lambda: self._acls.open(address=address).read(uid=user.acl_uid)
        )
        expected_name: str = self._resource_naming.acl_name(database_name=tree.name, user_name=user.user_name)
        if not acl:
            findings.missing(resource_type=ClusterResourceKind.ACL, uid=user.acl_uid, name=expected_name)
        elif acl.name != expected_name:
            findings.mismatch(resource_type=ClusterResourceKind.ACL, uid=user.acl_uid, name=acl.name)

    def _check_users(self, *, findings: TreeFindings, address: ClusterAddress, tree: DatabaseTree) -> None:
        listed_users: list[ClusterObject] = self._users.open(address=address).list_objects()
        report_foreign_users(findings=findings, tree=tree, listed_users=listed_users)
        report_mismatched_users(findings=findings, tree=tree, listed_users=listed_users)
        report_missing_users(findings=findings, tree=tree, listed_users=listed_users)


def report_foreign_users(
    *, findings: TreeFindings, tree: DatabaseTree, listed_users: list[ClusterObject]
) -> None:
    our_user_uids: set[int] = {user.user_uid for user in tree.permissions}
    our_roles: set[int] = {user.role_uid for user in tree.permissions}
    for listed in listed_users:
        if listed.uid not in our_user_uids and held_role_uids(user=listed) & our_roles:
            findings.foreign(resource_type=ClusterResourceKind.USER, uid=listed.uid, name=listed.name)


def report_mismatched_users(
    *, findings: TreeFindings, tree: DatabaseTree, listed_users: list[ClusterObject]
) -> None:
    ours_by_uid: dict[int, UserTree] = {user.user_uid: user for user in tree.permissions}
    for listed in listed_users:
        ours: UserTree | None = ours_by_uid.get(listed.uid)
        if ours and user_differs(listed=listed, ours=ours):
            findings.mismatch(resource_type=ClusterResourceKind.USER, uid=listed.uid, name=listed.name)


def user_differs(*, listed: ClusterObject, ours: UserTree) -> bool:
    return listed.name != ours.user_name or held_role_uids(user=listed) != {ours.role_uid}


def report_missing_users(
    *, findings: TreeFindings, tree: DatabaseTree, listed_users: list[ClusterObject]
) -> None:
    listed_uids: set[int] = {listed.uid for listed in listed_users}
    for user in tree.permissions:
        if user.user_uid not in listed_uids:
            findings.missing(resource_type=ClusterResourceKind.USER, uid=user.user_uid, name=user.user_name)


def check_database(*, findings: TreeFindings, tree: DatabaseTree, database: ClusterObject) -> None:
    permissions: list[RolePermission] = permissions_of(database=database)
    check_database_identity(findings=findings, tree=tree, database=database)
    report_foreign_permissions(findings=findings, tree=tree, permissions=permissions)
    report_missing_permissions(findings=findings, tree=tree, database=database, permissions=permissions)


def check_database_identity(*, findings: TreeFindings, tree: DatabaseTree, database: ClusterObject) -> None:
    if database.name != tree.name or database.fields.get(CRDT_FIELD) is True:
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
    *, findings: TreeFindings, tree: DatabaseTree, database: ClusterObject, permissions: list[RolePermission]
) -> None:
    held: set[tuple[int, int]] = {permission_pair(permission=permission) for permission in permissions}
    if expected_permissions(tree=tree) - held:
        findings.mismatch(resource_type=ClusterResourceKind.DATABASE, uid=tree.db_uid, name=database.name)


def permission_pair(*, permission: RolePermission) -> tuple[int, int]:
    return (permission.role_uid, permission.redis_acl_uid)


def check_role(*, findings: TreeFindings, tree: DatabaseTree, user: UserTree, role: ClusterObject) -> None:
    if role.name != user.role_name:
        findings.mismatch(resource_type=ClusterResourceKind.ROLE, uid=user.role_uid, name=role.name)
    if role.fields.get(RESOURCES_FIELD) != [database_scope(uids=[str(tree.db_uid)])]:
        findings.foreign(resource_type=ClusterResourceKind.ROLE, uid=user.role_uid, name=role.name)


def held_role_uids(*, user: ClusterObject) -> set[int]:
    role_uids: JsonValue = user.fields.get(ROLE_UIDS_FIELD)
    if not isinstance(role_uids, list):
        return set()
    return {uid for uid in role_uids if isinstance(uid, int)}


def database_scope(*, uids: list[str]) -> JsonValue:
    return RoleDatabaseScope(database_uids=uids).model_dump(mode="json", by_alias=True)


def permissions_of(*, database: ClusterObject) -> list[RolePermission]:
    if ROLES_PERMISSIONS_FIELD not in database.fields:
        return []
    return parse_cluster_body(
        body=database.fields.get(ROLES_PERMISSIONS_FIELD),
        adapter=ROLE_PERMISSIONS_ADAPTER,
        message_prefix=f"database {database.uid}, unreadable {ROLES_PERMISSIONS_FIELD}",
    )


def expected_permissions(*, tree: DatabaseTree) -> set[tuple[int, int]]:
    return {(user.role_uid, user.acl_uid) for user in tree.permissions}


class TreeFindings:
    def __init__(self, *, cluster_url: str) -> None:
        self._cluster_url: str = cluster_url
        self._missing: list[ErrorResource] = []
        self._mismatched: list[ErrorResource] = []
        self._foreign: list[ErrorResource] = []

    def missing(self, *, resource_type: ClusterResourceKind, uid: int, name: str) -> None:
        add_once(
            found=self._missing, resource=self._resource(resource_type=resource_type, uid=uid, name=name)
        )

    def mismatch(self, *, resource_type: ClusterResourceKind, uid: int, name: str | None = None) -> None:
        add_once(
            found=self._mismatched, resource=self._resource(resource_type=resource_type, uid=uid, name=name)
        )

    def foreign(self, *, resource_type: ClusterResourceKind, uid: int, name: str | None = None) -> None:
        add_once(
            found=self._foreign, resource=self._resource(resource_type=resource_type, uid=uid, name=name)
        )

    def raise_if_any(self, *, database_name: str) -> None:
        if self._missing:
            raise ResourceMissingError(
                message=f"{len(self._missing)} objects of database {database_name} that the request names "
                f"are not on {self._cluster_url}",
                resources=self._missing,
            )
        if self._mismatched:
            raise ResourceMismatchError(
                message=f"{len(self._mismatched)} objects of database {database_name} on {self._cluster_url} "
                "hold another name or kind than the request says",
                resources=self._mismatched,
            )
        if self._foreign:
            raise ForeignResourcesError(
                message=f"{len(self._foreign)} objects that are not in the request are attached to database "
                f"{database_name} on {self._cluster_url}",
                resources=self._foreign,
            )

    def _resource(self, *, resource_type: ClusterResourceKind, uid: int, name: str | None) -> ErrorResource:
        return ErrorResource(cluster_url=self._cluster_url, resource_type=resource_type, uid=uid, name=name)


def add_once(*, found: list[ErrorResource], resource: ErrorResource) -> None:
    if all(
        (item.cluster_url, item.resource_type, item.uid)
        != (resource.cluster_url, resource.resource_type, resource.uid)
        for item in found
    ):
        found.append(resource)
