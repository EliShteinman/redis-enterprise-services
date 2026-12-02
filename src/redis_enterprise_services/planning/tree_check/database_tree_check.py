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
from redis_enterprise_services.planning.creation.creation_steps import RolePermission
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, UserTree
from redis_enterprise_services.planning.tree_check.tree_findings import TreeFindings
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
        findings: TreeFindings = TreeFindings(database_name=tree.name)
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
        elif crdb_guid is not None and not crdb_is_gone:
            findings.local_database_missing(cluster_url=cluster_url, uid=tree.db_uid, name=tree.name)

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
            return
        if role.name != user.role_name:
            findings.mismatch(
                cluster_url=cluster.connection.api_url,
                resource_type=ClusterResourceKind.ROLE,
                uid=user.role_uid,
                name=role.name,
            )
        if role.fields.get(RESOURCES_FIELD) not in allowed_role_resources(tree=tree):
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
        if acl is not None and acl.name != expected_name:
            findings.mismatch(
                cluster_url=cluster.connection.api_url,
                resource_type=ClusterResourceKind.ACL,
                uid=user.acl_uid,
                name=acl.name,
            )

    def _check_users(self, *, findings: TreeFindings, cluster: ClusterResources, tree: DatabaseTree) -> None:
        by_uid: dict[int, UserTree] = {user.user_uid: user for user in tree.permissions}
        our_roles: set[int] = {user.role_uid for user in tree.permissions}
        for listed in cluster.of_kind(kind=self._users).list_objects():
            held: set[int] = held_role_uids(user=listed)
            ours: UserTree | None = by_uid.get(listed.uid)
            if ours is None:
                if held & our_roles:
                    findings.foreign(
                        cluster_url=cluster.connection.api_url,
                        resource_type=ClusterResourceKind.USER,
                        uid=listed.uid,
                        name=listed.name,
                    )
            elif listed.name != ours.user_name or held != {ours.role_uid}:
                findings.mismatch(
                    cluster_url=cluster.connection.api_url,
                    resource_type=ClusterResourceKind.USER,
                    uid=listed.uid,
                    name=listed.name,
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
    for permission in permissions_of(database=database):
        if (permission.role_uid, permission.redis_acl_uid) not in expected:
            findings.foreign(
                cluster_url=cluster_url, resource_type=ClusterResourceKind.ROLE, uid=permission.role_uid
            )
            findings.foreign(
                cluster_url=cluster_url, resource_type=ClusterResourceKind.ACL, uid=permission.redis_acl_uid
            )


def has_expected_crdb(*, database: ClusterObject, crdb_guid: str | None) -> bool:
    if crdb_guid is None:
        return database.fields.get(CRDT_FIELD) is not True
    return database.fields.get(CRDT_GUID_FIELD) == crdb_guid


def held_role_uids(*, user: ClusterObject) -> set[int]:
    role_uids: JsonValue = user.fields.get(ROLE_UIDS_FIELD)
    return {uid for uid in role_uids if isinstance(uid, int)} if isinstance(role_uids, list) else set()


def allowed_role_resources(*, tree: DatabaseTree) -> tuple[JsonValue, JsonValue]:
    scoped: JsonValue = [database_scope(uids=[str(tree.db_uid)])]
    left_by_its_deleted_database: JsonValue = [database_scope(uids=[])]
    return scoped, left_by_its_deleted_database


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
