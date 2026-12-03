from pydantic import ConfigDict, JsonValue, TypeAdapter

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
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError, with_cluster_url
from redis_enterprise_services.planning.role_permissions import RolePermission
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, UserTree
from redis_enterprise_services.planning.tree_check.tree_findings import TreeFindings
from redis_enterprise_services.planning.tree_check.whole_tree_findings import WholeTreeFindings
from redis_enterprise_services.planning.user_resources import UserResourceNaming
from redis_enterprise_services.resources.models import NewAcl, NewRole, NewUser
from redis_enterprise_services.resources.resource_kind import ResourceKind
from redis_enterprise_services.steps.cluster_resources import ClusterResources, ClusterResourcesOpener

ROLE_PERMISSIONS_ADAPTER: TypeAdapter[list[RolePermission]] = TypeAdapter(
    type=list[RolePermission], config=ConfigDict(hide_input_in_errors=True)
)


class DatabaseTreeCheck:
    def __init__(
        self,
        *,
        databases: ResourceKind[DatabaseToCreate],
        acls: ResourceKind[NewAcl],
        roles: ResourceKind[NewRole],
        users: ResourceKind[NewUser],
        resource_naming: UserResourceNaming,
        clusters: ClusterResourcesOpener,
    ) -> None:
        self._databases: ResourceKind[DatabaseToCreate] = databases
        self._acls: ResourceKind[NewAcl] = acls
        self._roles: ResourceKind[NewRole] = roles
        self._users: ResourceKind[NewUser] = users
        self._resource_naming: UserResourceNaming = resource_naming
        self._clusters: ClusterResourcesOpener = clusters

    def ensure_only_the_tree(self, *, address: ClusterAddress, tree: DatabaseTree) -> None:
        self._ensure(findings=TreeFindings(database_name=tree.name), address=address, tree=tree)

    def ensure_the_whole_tree(
        self, *, address: ClusterAddress, tree: DatabaseTree, kept_user_names: set[str]
    ) -> None:
        self._ensure(
            findings=WholeTreeFindings(database_name=tree.name, kept_user_names=kept_user_names),
            address=address,
            tree=tree,
        )

    def _ensure(self, *, findings: TreeFindings, address: ClusterAddress, tree: DatabaseTree) -> None:
        self.collect(
            findings=findings,
            cluster=self._clusters.open(address=address),
            tree=tree,
            crdb_guid=None,
            crdb_is_gone=False,
        )
        findings.raise_if_any()

    def collect(
        self,
        *,
        findings: TreeFindings,
        cluster: ClusterResources,
        tree: DatabaseTree,
        crdb_guid: str | None,
        crdb_is_gone: bool,
    ) -> None:
        try:
            self._collect(
                findings=findings, cluster=cluster, tree=tree, crdb_guid=crdb_guid, crdb_is_gone=crdb_is_gone
            )
        except RedisEnterpriseServicesError as error:
            with_cluster_url(error=error, cluster_url=cluster.connection.api_url)
            raise

    def _collect(
        self,
        *,
        findings: TreeFindings,
        cluster: ClusterResources,
        tree: DatabaseTree,
        crdb_guid: str | None,
        crdb_is_gone: bool,
    ) -> None:
        self._check_database(
            findings=findings, cluster=cluster, tree=tree, crdb_guid=crdb_guid, crdb_is_gone=crdb_is_gone
        )
        self._check_other_databases(findings=findings, cluster=cluster, tree=tree)
        for user in tree.permissions:
            self._check_role(findings=findings, cluster=cluster, tree=tree, user=user)
            self._check_acl(findings=findings, cluster=cluster, tree=tree, user=user)
        self._check_users(findings=findings, cluster=cluster, tree=tree)

    def _check_database(
        self,
        *,
        findings: TreeFindings,
        cluster: ClusterResources,
        tree: DatabaseTree,
        crdb_guid: str | None,
        crdb_is_gone: bool,
    ) -> None:
        cluster_url: str = cluster.connection.api_url
        database: ClusterObject | None = none_if_not_found(
            call=lambda: cluster.of_kind(kind=self._databases).read_created(uid=tree.db_uid)
        )
        if database is not None and crdb_is_gone:
            findings.mismatch(
                cluster_url=cluster_url,
                resource_type=ClusterResourceKind.DATABASE,
                uid=tree.db_uid,
                name=database.name,
            )
        elif database is not None:
            check_database(
                findings=findings, cluster_url=cluster_url, tree=tree, database=database, crdb_guid=crdb_guid
            )
        else:
            report_missing_database(
                findings=findings,
                cluster_url=cluster_url,
                tree=tree,
                crdb_guid=crdb_guid,
                crdb_is_gone=crdb_is_gone,
            )

    def _check_other_databases(
        self, *, findings: TreeFindings, cluster: ClusterResources, tree: DatabaseTree
    ) -> None:
        our_roles: set[int] = {user.role_uid for user in tree.permissions}
        our_acls: set[int] = {user.acl_uid for user in tree.permissions}
        for database in cluster.of_kind(kind=self._databases).list_objects():
            if database.uid == tree.db_uid:
                continue
            for permission in permissions_of(database=database):
                if permission.role_uid in our_roles or permission.redis_acl_uid in our_acls:
                    findings.foreign(
                        cluster_url=cluster.connection.api_url,
                        resource_type=ClusterResourceKind.DATABASE,
                        uid=database.uid,
                        name=database.name,
                    )

    def _check_role(
        self, *, findings: TreeFindings, cluster: ClusterResources, tree: DatabaseTree, user: UserTree
    ) -> None:
        role: ClusterObject | None = none_if_not_found(
            call=lambda: cluster.of_kind(kind=self._roles).read_created(uid=user.role_uid)
        )
        if role is None:
            findings.missing_object(
                cluster_url=cluster.connection.api_url,
                resource_type=ClusterResourceKind.ROLE,
                uid=user.role_uid,
                name=user.role_name,
                user_name=user.user_name,
            )
            return
        if role.name != user.role_name:
            findings.mismatch(
                cluster_url=cluster.connection.api_url,
                resource_type=ClusterResourceKind.ROLE,
                uid=user.role_uid,
                name=role.name,
            )
        resources: JsonValue = role.fields.get(RESOURCES_FIELD)
        if resources == database_scopes(uids=[]):
            findings.role_left_by_its_deleted_database(
                cluster_url=cluster.connection.api_url, uid=user.role_uid, name=role.name
            )
        elif resources != database_scopes(uids=[str(tree.db_uid)]):
            findings.foreign(
                cluster_url=cluster.connection.api_url,
                resource_type=ClusterResourceKind.ROLE,
                uid=user.role_uid,
                name=role.name,
            )

    def _check_acl(
        self, *, findings: TreeFindings, cluster: ClusterResources, tree: DatabaseTree, user: UserTree
    ) -> None:
        acl: ClusterObject | None = none_if_not_found(
            call=lambda: cluster.of_kind(kind=self._acls).read_created(uid=user.acl_uid)
        )
        expected_name: str = self._resource_naming.acl_name(database_name=tree.name, user_name=user.user_name)
        if acl is None:
            findings.missing_object(
                cluster_url=cluster.connection.api_url,
                resource_type=ClusterResourceKind.ACL,
                uid=user.acl_uid,
                name=expected_name,
                user_name=user.user_name,
            )
        elif acl.name != expected_name:
            findings.mismatch(
                cluster_url=cluster.connection.api_url,
                resource_type=ClusterResourceKind.ACL,
                uid=user.acl_uid,
                name=acl.name,
            )

    def _check_users(self, *, findings: TreeFindings, cluster: ClusterResources, tree: DatabaseTree) -> None:
        listed_users: list[ClusterObject] = cluster.of_kind(kind=self._users).list_objects()
        check_listed_users(
            findings=findings, cluster_url=cluster.connection.api_url, tree=tree, listed_users=listed_users
        )
        report_missing_users(
            findings=findings,
            cluster_url=cluster.connection.api_url,
            tree=tree,
            listed_uids={listed.uid for listed in listed_users},
        )


def check_database(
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
    expected: set[tuple[int, int]] = expected_permissions(tree=tree)
    held: set[tuple[int, int]] = set()
    for permission in permissions_of(database=database):
        held.add((permission.role_uid, permission.redis_acl_uid))
        if (permission.role_uid, permission.redis_acl_uid) not in expected:
            findings.foreign(
                cluster_url=cluster_url, resource_type=ClusterResourceKind.ROLE, uid=permission.role_uid
            )
            findings.foreign(
                cluster_url=cluster_url, resource_type=ClusterResourceKind.ACL, uid=permission.redis_acl_uid
            )
    for user in tree.permissions:
        if (user.role_uid, user.acl_uid) not in held:
            findings.missing_role_permission(
                cluster_url=cluster_url, uid=tree.db_uid, name=database.name, user_name=user.user_name
            )


def report_missing_database(
    *, findings: TreeFindings, cluster_url: str, tree: DatabaseTree, crdb_guid: str | None, crdb_is_gone: bool
) -> None:
    findings.missing_object(
        cluster_url=cluster_url,
        resource_type=ClusterResourceKind.DATABASE,
        uid=tree.db_uid,
        name=tree.name,
        user_name=None,
    )
    if crdb_guid is not None and not crdb_is_gone:
        findings.local_database_missing(cluster_url=cluster_url, uid=tree.db_uid, name=tree.name)


def check_listed_users(
    *, findings: TreeFindings, cluster_url: str, tree: DatabaseTree, listed_users: list[ClusterObject]
) -> None:
    by_uid: dict[int, UserTree] = {user.user_uid: user for user in tree.permissions}
    our_roles: set[int] = {user.role_uid for user in tree.permissions}
    for listed in listed_users:
        held: set[int] = held_role_uids(user=listed)
        ours: UserTree | None = by_uid.get(listed.uid)
        if ours is None:
            if held & our_roles:
                findings.foreign(
                    cluster_url=cluster_url,
                    resource_type=ClusterResourceKind.USER,
                    uid=listed.uid,
                    name=listed.name,
                )
        elif listed.name != ours.user_name or held != {ours.role_uid}:
            findings.mismatch(
                cluster_url=cluster_url,
                resource_type=ClusterResourceKind.USER,
                uid=listed.uid,
                name=listed.name,
            )


def report_missing_users(
    *, findings: TreeFindings, cluster_url: str, tree: DatabaseTree, listed_uids: set[int]
) -> None:
    for user in tree.permissions:
        if user.user_uid not in listed_uids:
            findings.missing_object(
                cluster_url=cluster_url,
                resource_type=ClusterResourceKind.USER,
                uid=user.user_uid,
                name=user.user_name,
                user_name=user.user_name,
            )


def has_expected_crdb(*, database: ClusterObject, crdb_guid: str | None) -> bool:
    if crdb_guid is None:
        return database.fields.get(CRDT_FIELD) is not True
    return database.fields.get(CRDT_GUID_FIELD) == crdb_guid


def held_role_uids(*, user: ClusterObject) -> set[int]:
    role_uids: JsonValue = user.fields.get(ROLE_UIDS_FIELD)
    return {uid for uid in role_uids if isinstance(uid, int)} if isinstance(role_uids, list) else set()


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
