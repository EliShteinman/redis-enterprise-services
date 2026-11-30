from pydantic import ConfigDict, JsonValue, TypeAdapter

from redis_enterprise_services.cluster.bodies import parse_cluster_body
from redis_enterprise_services.cluster.models import ClusterTarget
from redis_enterprise_services.cluster.rejection_kind import none_if_not_found
from redis_enterprise_services.config.redis_api.redis_api_settings import ClusterApiFields, RoleApiSettings
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.enums.operation import ResourceType
from redis_enterprise_services.exceptions.base import ErrorResource
from redis_enterprise_services.exceptions.planning import ForeignResourcesError, ResourceMismatchError
from redis_enterprise_services.planning.creation_steps import RolePermission
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, UserTree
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
        findings: TreeFindings = TreeFindings(cluster_url=target.api_url)
        database: ClusterObject | None = none_if_not_found(
            call=lambda: self._databases.read_created(target=target, uid=tree.db_uid)
        )
        if database is not None:
            self._check_database(findings=findings, tree=tree, database=database)
        self._check_other_databases(findings=findings, target=target, tree=tree)
        for user in tree.permissions:
            self._check_role(findings=findings, target=target, tree=tree, user=user)
            self._check_acl(findings=findings, target=target, tree=tree, user=user)
        self._check_users(findings=findings, target=target, tree=tree)
        findings.raise_if_any(database_name=tree.name)

    def _check_database(self, *, findings: TreeFindings, tree: DatabaseTree, database: ClusterObject) -> None:
        if database.name != tree.name or database.fields.get(self._fields.crdt) is True:
            findings.mismatch(resource_type=ResourceType.DATABASE, uid=tree.db_uid, name=database.name)
        expected: set[tuple[int, int]] = expected_permissions(tree=tree)
        for permission in self._permissions_of(database=database):
            if (permission.role_uid, permission.redis_acl_uid) not in expected:
                findings.foreign(resource_type=ResourceType.ROLE, uid=permission.role_uid)
                findings.foreign(resource_type=ResourceType.ACL, uid=permission.redis_acl_uid)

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
                        resource_type=ResourceType.DATABASE, uid=database.uid, name=database.name
                    )

    def _check_role(
        self, *, findings: TreeFindings, target: ClusterTarget, tree: DatabaseTree, user: UserTree
    ) -> None:
        role: ClusterObject | None = none_if_not_found(
            call=lambda: self._roles.read_created(target=target, uid=user.role_uid)
        )
        if role is None:
            return
        if role.name != user.role_name:
            findings.mismatch(resource_type=ResourceType.ROLE, uid=user.role_uid, name=role.name)
        if role.fields.get(self._fields.resources) not in self._allowed_role_resources(tree=tree):
            findings.foreign(resource_type=ResourceType.ROLE, uid=user.role_uid, name=role.name)

    def _check_acl(
        self, *, findings: TreeFindings, target: ClusterTarget, tree: DatabaseTree, user: UserTree
    ) -> None:
        acl: ClusterObject | None = none_if_not_found(
            call=lambda: self._acls.read_created(target=target, uid=user.acl_uid)
        )
        expected_name: str = self._resource_naming.acl_name(database_name=tree.name, user_name=user.user_name)
        if acl is not None and acl.name != expected_name:
            findings.mismatch(resource_type=ResourceType.ACL, uid=user.acl_uid, name=acl.name)

    def _check_users(self, *, findings: TreeFindings, target: ClusterTarget, tree: DatabaseTree) -> None:
        by_uid: dict[int, UserTree] = {user.user_uid: user for user in tree.permissions}
        our_roles: set[int] = {user.role_uid for user in tree.permissions}
        for listed in self._users.list_objects(target=target):
            role_uids: JsonValue = listed.fields.get(self._fields.role_uids)
            held: set[int] = (
                {uid for uid in role_uids if isinstance(uid, int)} if isinstance(role_uids, list) else set()
            )
            ours: UserTree | None = by_uid.get(listed.uid)
            if ours is None:
                if held & our_roles:
                    findings.foreign(resource_type=ResourceType.USER, uid=listed.uid, name=listed.name)
            elif listed.name != ours.user_name or held != {ours.role_uid}:
                findings.mismatch(resource_type=ResourceType.USER, uid=listed.uid, name=listed.name)

    def _allowed_role_resources(self, *, tree: DatabaseTree) -> tuple[JsonValue, JsonValue]:
        scoped: JsonValue = [self._scope(uids=[str(tree.db_uid)])]
        left_by_its_deleted_database: JsonValue = [self._scope(uids=[])]
        return scoped, left_by_its_deleted_database

    def _scope(self, *, uids: list[str]) -> JsonValue:
        return RoleResourceScope(type=self._role.database_resource_type, uids=uids).model_dump(mode="json")

    def _permissions_of(self, *, database: ClusterObject) -> list[RolePermission]:
        name: str = self._fields.roles_permissions
        if name not in database.fields and name in self._fields_defaulting_to_empty_list:
            return []
        return parse_cluster_body(
            body=database.fields.get(name),
            adapter=ROLE_PERMISSIONS_ADAPTER,
            message_prefix=f"database {database.uid}, unreadable {name}",
        )


def expected_permissions(*, tree: DatabaseTree) -> set[tuple[int, int]]:
    return {(user.role_uid, user.acl_uid) for user in tree.permissions}


class TreeFindings:
    def __init__(self, *, cluster_url: str) -> None:
        self._cluster_url: str = cluster_url
        self._mismatched: list[ErrorResource] = []
        self._foreign: list[ErrorResource] = []

    def mismatch(self, *, resource_type: ResourceType, uid: int, name: str | None = None) -> None:
        add_once(
            found=self._mismatched, resource=self._resource(resource_type=resource_type, uid=uid, name=name)
        )

    def foreign(self, *, resource_type: ResourceType, uid: int, name: str | None = None) -> None:
        add_once(
            found=self._foreign, resource=self._resource(resource_type=resource_type, uid=uid, name=name)
        )

    def raise_if_any(self, *, database_name: str) -> None:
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

    def _resource(self, *, resource_type: ResourceType, uid: int, name: str | None) -> ErrorResource:
        return ErrorResource(cluster_url=self._cluster_url, resource_type=resource_type, uid=uid, name=name)


def add_once(*, found: list[ErrorResource], resource: ErrorResource) -> None:
    if all(
        (item.cluster_url, item.resource_type, item.uid)
        != (resource.cluster_url, resource.resource_type, resource.uid)
        for item in found
    ):
        found.append(resource)
