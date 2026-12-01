from pydantic import ConfigDict, JsonValue, TypeAdapter

from redis_enterprise_services.cluster.bodies import parse_cluster_body
from redis_enterprise_services.cluster.models import ClusterTarget
from redis_enterprise_services.cluster.rejection_kind import none_if_not_found
from redis_enterprise_services.config.redis_api.redis_api_settings import ClusterApiFields, RoleApiSettings
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.enums.operation import ResourceType
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError, with_cluster_url
from redis_enterprise_services.planning.creation.creation_steps import RolePermission
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, UserTree
from redis_enterprise_services.planning.tree_check.tree_findings import TreeFindings
from redis_enterprise_services.planning.tree_check.whole_tree_findings import WholeTreeFindings
from redis_enterprise_services.resources.models import (
    ClusterObject,
    NewAcl,
    NewRole,
    NewUser,
    RoleResourceScope,
)
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository

ROLE_PERMISSIONS_ADAPTER: TypeAdapter[list[RolePermission]] = TypeAdapter(
    type=list[RolePermission], config=ConfigDict(hide_input_in_errors=True)
)


class DatabaseTreeCheck:
    def __init__(
        self,
        *,
        databases: RestResourceRepository[NewDatabase],
        acls: RestResourceRepository[NewAcl],
        roles: RestResourceRepository[NewRole],
        users: RestResourceRepository[NewUser],
        resource_naming: UserResourceNaming,
        fields: ClusterApiFields,
        role: RoleApiSettings,
        fields_defaulting_to_empty_list: frozenset[str],
    ) -> None:
        self._databases: RestResourceRepository[NewDatabase] = databases
        self._acls: RestResourceRepository[NewAcl] = acls
        self._roles: RestResourceRepository[NewRole] = roles
        self._users: RestResourceRepository[NewUser] = users
        self._resource_naming: UserResourceNaming = resource_naming
        self._fields: ClusterApiFields = fields
        self._role: RoleApiSettings = role
        self._fields_defaulting_to_empty_list: frozenset[str] = fields_defaulting_to_empty_list

    def ensure_only_the_tree(self, *, target: ClusterTarget, tree: DatabaseTree) -> None:
        findings: TreeFindings = TreeFindings(database_name=tree.name)
        self.collect(findings=findings, target=target, tree=tree, crdb_guid=None)
        findings.raise_if_any()

    def ensure_the_whole_tree(
        self, *, target: ClusterTarget, tree: DatabaseTree, kept_user_names: set[str]
    ) -> None:
        findings: WholeTreeFindings = WholeTreeFindings(
            database_name=tree.name, kept_user_names=kept_user_names
        )
        self.collect(findings=findings, target=target, tree=tree, crdb_guid=None)
        findings.raise_if_any()

    def collect(
        self,
        *,
        findings: TreeFindings,
        target: ClusterTarget,
        tree: DatabaseTree,
        crdb_guid: str | None,
        crdb_is_gone: bool = False,
    ) -> None:
        try:
            self._collect(
                findings=findings, target=target, tree=tree, crdb_guid=crdb_guid, crdb_is_gone=crdb_is_gone
            )
        except RedisEnterpriseServicesError as error:
            with_cluster_url(error=error, cluster_url=target.api_url)
            raise

    def _collect(
        self,
        *,
        findings: TreeFindings,
        target: ClusterTarget,
        tree: DatabaseTree,
        crdb_guid: str | None,
        crdb_is_gone: bool,
    ) -> None:
        database: ClusterObject | None = none_if_not_found(
            call=lambda: self._databases.read_created(target=target, uid=tree.db_uid)
        )
        if database is not None and crdb_is_gone:
            findings.mismatch(
                cluster_url=target.api_url,
                resource_type=ResourceType.DATABASE,
                uid=tree.db_uid,
                name=database.name,
            )
        elif database is not None:
            self._check_database(
                findings=findings, target=target, tree=tree, database=database, crdb_guid=crdb_guid
            )
        else:
            self._report_missing_database(
                findings=findings, target=target, tree=tree, crdb_guid=crdb_guid, crdb_is_gone=crdb_is_gone
            )
        self._check_other_databases(findings=findings, target=target, tree=tree)
        for user in tree.permissions:
            self._check_role(findings=findings, target=target, tree=tree, user=user)
            self._check_acl(findings=findings, target=target, tree=tree, user=user)
        self._check_users(findings=findings, target=target, tree=tree)

    def _report_missing_database(
        self,
        *,
        findings: TreeFindings,
        target: ClusterTarget,
        tree: DatabaseTree,
        crdb_guid: str | None,
        crdb_is_gone: bool,
    ) -> None:
        findings.missing_object(
            cluster_url=target.api_url,
            resource_type=ResourceType.DATABASE,
            uid=tree.db_uid,
            name=tree.name,
            user_name=None,
        )
        if crdb_guid is not None and not crdb_is_gone:
            findings.missing(cluster_url=target.api_url, uid=tree.db_uid, name=tree.name)

    def _check_database(
        self,
        *,
        findings: TreeFindings,
        target: ClusterTarget,
        tree: DatabaseTree,
        database: ClusterObject,
        crdb_guid: str | None,
    ) -> None:
        if database.name != tree.name or not self._is_of_kind(database=database, crdb_guid=crdb_guid):
            findings.mismatch(
                cluster_url=target.api_url,
                resource_type=ResourceType.DATABASE,
                uid=tree.db_uid,
                name=database.name,
            )
        expected: set[tuple[int, int]] = expected_permissions(tree=tree)
        held: set[tuple[int, int]] = set()
        for permission in self._permissions_of(database=database):
            held.add((permission.role_uid, permission.redis_acl_uid))
            if (permission.role_uid, permission.redis_acl_uid) not in expected:
                findings.foreign(
                    cluster_url=target.api_url, resource_type=ResourceType.ROLE, uid=permission.role_uid
                )
                findings.foreign(
                    cluster_url=target.api_url, resource_type=ResourceType.ACL, uid=permission.redis_acl_uid
                )
        for user in tree.permissions:
            if (user.role_uid, user.acl_uid) not in held:
                findings.missing_pair(
                    cluster_url=target.api_url, uid=tree.db_uid, name=database.name, user_name=user.user_name
                )

    def _is_of_kind(self, *, database: ClusterObject, crdb_guid: str | None) -> bool:
        if crdb_guid is None:
            return database.fields.get(self._fields.crdt) is not True
        return database.fields.get(self._fields.crdt_guid) == crdb_guid

    def _check_other_databases(
        self, *, findings: TreeFindings, target: ClusterTarget, tree: DatabaseTree
    ) -> None:
        our_roles: set[int] = {user.role_uid for user in tree.permissions}
        our_acls: set[int] = {user.acl_uid for user in tree.permissions}
        for database in self._databases.list_objects(target=target):
            if database.uid == tree.db_uid:
                continue
            for permission in self._permissions_of(database=database):
                if permission.role_uid in our_roles or permission.redis_acl_uid in our_acls:
                    findings.foreign(
                        cluster_url=target.api_url,
                        resource_type=ResourceType.DATABASE,
                        uid=database.uid,
                        name=database.name,
                    )

    def _check_role(
        self, *, findings: TreeFindings, target: ClusterTarget, tree: DatabaseTree, user: UserTree
    ) -> None:
        role: ClusterObject | None = none_if_not_found(
            call=lambda: self._roles.read_created(target=target, uid=user.role_uid)
        )
        if role is None:
            findings.missing_object(
                cluster_url=target.api_url,
                resource_type=ResourceType.ROLE,
                uid=user.role_uid,
                name=user.role_name,
                user_name=user.user_name,
            )
            return
        if role.name != user.role_name:
            findings.mismatch(
                cluster_url=target.api_url, resource_type=ResourceType.ROLE, uid=user.role_uid, name=role.name
            )
        resources: JsonValue = role.fields.get(self._fields.resources)
        if resources == self._scope(uids=[]):
            findings.role_left_by_its_deleted_database(
                cluster_url=target.api_url, uid=user.role_uid, name=role.name
            )
        elif resources != self._scope(uids=[str(tree.db_uid)]):
            findings.foreign(
                cluster_url=target.api_url, resource_type=ResourceType.ROLE, uid=user.role_uid, name=role.name
            )

    def _check_acl(
        self, *, findings: TreeFindings, target: ClusterTarget, tree: DatabaseTree, user: UserTree
    ) -> None:
        acl: ClusterObject | None = none_if_not_found(
            call=lambda: self._acls.read_created(target=target, uid=user.acl_uid)
        )
        expected_name: str = self._resource_naming.acl_name(database_name=tree.name, user_name=user.user_name)
        if acl is None:
            findings.missing_object(
                cluster_url=target.api_url,
                resource_type=ResourceType.ACL,
                uid=user.acl_uid,
                name=expected_name,
                user_name=user.user_name,
            )
        elif acl.name != expected_name:
            findings.mismatch(
                cluster_url=target.api_url, resource_type=ResourceType.ACL, uid=user.acl_uid, name=acl.name
            )

    def _check_users(self, *, findings: TreeFindings, target: ClusterTarget, tree: DatabaseTree) -> None:
        by_uid: dict[int, UserTree] = {user.user_uid: user for user in tree.permissions}
        our_roles: set[int] = {user.role_uid for user in tree.permissions}
        listed_users: list[ClusterObject] = self._users.list_objects(target=target)
        for listed in listed_users:
            role_uids: JsonValue = listed.fields.get(self._fields.role_uids)
            held: set[int] = (
                {uid for uid in role_uids if isinstance(uid, int)} if isinstance(role_uids, list) else set()
            )
            ours: UserTree | None = by_uid.get(listed.uid)
            if ours is None:
                if held & our_roles:
                    findings.foreign(
                        cluster_url=target.api_url,
                        resource_type=ResourceType.USER,
                        uid=listed.uid,
                        name=listed.name,
                    )
            elif listed.name != ours.user_name or held != {ours.role_uid}:
                findings.mismatch(
                    cluster_url=target.api_url,
                    resource_type=ResourceType.USER,
                    uid=listed.uid,
                    name=listed.name,
                )
        listed_uids: set[int] = {listed.uid for listed in listed_users}
        for user in tree.permissions:
            if user.user_uid not in listed_uids:
                findings.missing_object(
                    cluster_url=target.api_url,
                    resource_type=ResourceType.USER,
                    uid=user.user_uid,
                    name=user.user_name,
                    user_name=user.user_name,
                )

    def _scope(self, *, uids: list[str]) -> JsonValue:
        return [RoleResourceScope(type=self._role.database_resource_type, uids=uids).model_dump(mode="json")]

    def permissions_in(self, *, fields: dict[str, JsonValue], subject: str) -> list[RolePermission]:
        name: str = self._fields.roles_permissions
        if name not in fields and name in self._fields_defaulting_to_empty_list:
            return []
        return parse_cluster_body(
            body=fields.get(name),
            adapter=ROLE_PERMISSIONS_ADAPTER,
            message_prefix=f"{subject}, unreadable {name}",
        )

    def _permissions_of(self, *, database: ClusterObject) -> list[RolePermission]:
        return self.permissions_in(fields=database.fields, subject=f"database {database.uid}")


def expected_permissions(*, tree: DatabaseTree) -> set[tuple[int, int]]:
    return {(user.role_uid, user.acl_uid) for user in tree.permissions}
