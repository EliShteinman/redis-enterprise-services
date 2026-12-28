from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.rejection_kind import none_if_not_found
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource
from redis_enterprise_services.dtos.cluster.stored_objects import (
    StoredAcl,
    StoredDatabase,
    StoredRole,
    StoredUser,
)
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, UserTree
from redis_enterprise_services.planning.tree_check.database_checks import check_database
from redis_enterprise_services.planning.tree_check.role_checks import check_role
from redis_enterprise_services.planning.tree_check.user_checks import (
    report_foreign_users,
    report_mismatched_users,
    report_missing_users,
)
from redis_enterprise_services.planning.tree_findings import TreeFindings
from redis_enterprise_services.resources.models import NewAcl, NewRole, NewUser
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener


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
        findings: TreeFindings = TreeFindings(cluster_url=address.api_url)
        self._check_database(findings=findings, address=address, tree=tree)
        self._check_other_databases(findings=findings, address=address, tree=tree)
        for user in tree.permissions:
            self._check_role(findings=findings, address=address, tree=tree, user=user)
            self._check_acl(findings=findings, address=address, tree=tree, user=user)
        self._check_users(findings=findings, address=address, tree=tree)
        findings.raise_if_any(database_name=tree.name)

    def _check_database(self, *, findings: TreeFindings, address: ClusterAddress, tree: DatabaseTree) -> None:
        database: CreatedResource[StoredDatabase] | None = none_if_not_found(
            call=lambda: self._databases.open(address=address).read(uid=tree.db_uid)
        )
        if not database:
            findings.missing(resource_type=ClusterResourceKind.DATABASE, uid=tree.db_uid, name=tree.name)
            return
        check_database(findings=findings, tree=tree, database=database.fields)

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
                        resource_type=ClusterResourceKind.DATABASE, uid=database.uid, name=database.name
                    )

    def _check_role(
        self, *, findings: TreeFindings, address: ClusterAddress, tree: DatabaseTree, user: UserTree
    ) -> None:
        role: CreatedResource[StoredRole] | None = none_if_not_found(
            call=lambda: self._roles.open(address=address).read(uid=user.role_uid)
        )
        if not role:
            findings.missing(resource_type=ClusterResourceKind.ROLE, uid=user.role_uid, name=user.role_name)
            return
        check_role(findings=findings, tree=tree, user=user, role=role.fields)

    def _check_acl(
        self, *, findings: TreeFindings, address: ClusterAddress, tree: DatabaseTree, user: UserTree
    ) -> None:
        acl: CreatedResource[StoredAcl] | None = none_if_not_found(
            call=lambda: self._acls.open(address=address).read(uid=user.acl_uid)
        )
        expected_name: str = self._resource_naming.acl_name(database_name=tree.name, user_name=user.user_name)
        if not acl:
            findings.missing(resource_type=ClusterResourceKind.ACL, uid=user.acl_uid, name=expected_name)
        elif acl.name != expected_name:
            findings.mismatch(resource_type=ClusterResourceKind.ACL, uid=user.acl_uid, name=acl.name)

    def _check_users(self, *, findings: TreeFindings, address: ClusterAddress, tree: DatabaseTree) -> None:
        listed_users: list[StoredUser] = self._users.open(address=address).list_objects()
        report_foreign_users(findings=findings, tree=tree, listed_users=listed_users)
        report_mismatched_users(findings=findings, tree=tree, listed_users=listed_users)
        report_missing_users(findings=findings, tree=tree, listed_users=listed_users)
