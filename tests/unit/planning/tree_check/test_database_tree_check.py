from collections.abc import Callable
from unittest.mock import MagicMock, create_autospec

import pytest

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource, NamedResource
from redis_enterprise_services.dtos.cluster.stored_objects import (
    StoredAcl,
    StoredDatabase,
    StoredRole,
    StoredRoleScope,
    StoredUser,
)
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import (
    ClusterRejectedRequestError,
    UnreadableClusterResponseError,
)
from redis_enterprise_services.exceptions.planning import (
    ForeignResourcesError,
    LocalDatabaseMissingError,
    ResourceMismatchError,
    ResourceMissingError,
)
from redis_enterprise_services.models.role_permission import RolePermission
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, UserTree
from redis_enterprise_services.planning.tree_check.database_checks import CrdbPresence
from redis_enterprise_services.planning.tree_check.database_tree_check import DatabaseTreeCheck
from redis_enterprise_services.planning.tree_check.tree_findings import TreeFindings
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository

ADDRESS: ClusterAddress = ClusterAddress(network="local", api_url="https://cluster-a.net-a:9443")
TREE: DatabaseTree = DatabaseTree(
    db_uid=7,
    name="orders",
    permissions=[UserTree(user_uid=12, user_name="app", role_uid=4, role_name="orders-app-role", acl_uid=9)],
)
NOT_FOUND: ClusterRejectedRequestError = ClusterRejectedRequestError(
    message="m", cluster_status_code=404, cluster_error_code="not_found"
)


def created[TStored: NamedResource](*, stored: TStored) -> CreatedResource[TStored]:
    return CreatedResource(uid=stored.uid, name=stored.name, action_uid=None, fields=stored)


def database_with(*permissions: tuple[int, int], uid: int = 7, name: str = "orders") -> StoredDatabase:
    return StoredDatabase(
        uid=uid,
        name=name,
        roles_permissions=[RolePermission(role_uid=role, redis_acl_uid=acl) for role, acl in permissions],
    )


def role_on(*, databases: list[str], name: str = "orders-app-role") -> StoredRole:
    return StoredRole(uid=4, name=name, resources=[StoredRoleScope(type="db", uids=databases)])


def repository(
    *,
    read: CreatedResource | Exception | None = None,
    listed: list[StoredDatabase] | list[StoredUser] | Exception | None = None,
) -> MagicMock:
    mock: MagicMock = create_autospec(spec=RestResourceRepository, instance=True)
    mock.read.side_effect = [read]
    mock.list_objects.side_effect = [listed or []]
    return mock


DATABASE: CreatedResource[StoredDatabase] = created(stored=database_with((4, 9)))
ROLE: CreatedResource[StoredRole] = created(stored=role_on(databases=["7"]))
ACL: CreatedResource[StoredAcl] = created(stored=StoredAcl(uid=9, name="orders-app-acl"))
USER: StoredUser = StoredUser(uid=12, name="app", role_uids=[4])

type CheckOf = Callable[..., DatabaseTreeCheck]


def opener_of(*, repository: MagicMock) -> MagicMock:
    opener: MagicMock = create_autospec(spec=ResourceRepositoryOpener, instance=True)
    opener.open.return_value = repository
    return opener


def check_with(
    *,
    database: CreatedResource | Exception = DATABASE,
    other_databases: list[StoredDatabase] | Exception | None = None,
    role: CreatedResource | Exception = ROLE,
    acl: CreatedResource | Exception = ACL,
    users: list[StoredUser] | None = None,
) -> DatabaseTreeCheck:
    return DatabaseTreeCheck(
        databases=opener_of(repository=repository(read=database, listed=other_databases)),
        acls=opener_of(repository=repository(read=acl)),
        roles=opener_of(repository=repository(read=role)),
        users=opener_of(repository=repository(listed=[USER] if users is None else users)),
        resource_naming=UserResourceNaming(settings=UserResourcesSettings.load()),
    )


@pytest.fixture
def check_of() -> CheckOf:
    def check(
        *,
        database: CreatedResource | Exception = DATABASE,
        other_databases: list[StoredDatabase] | Exception | None = None,
        role: CreatedResource | Exception = ROLE,
        acl: CreatedResource | Exception = ACL,
        users: list[StoredUser] | None = None,
    ) -> DatabaseTreeCheck:
        return check_with(database=database, other_databases=other_databases, role=role, acl=acl, users=users)

    return check


def test_the_tree_the_creation_made_passes(check_of: CheckOf) -> None:
    check_of().ensure_exactly_the_tree(address=ADDRESS, tree=TREE)


@pytest.mark.parametrize(
    argnames=("changes", "missing"),
    argvalues=[
        pytest.param({"database": NOT_FOUND}, [("database", 7, "orders")], id="database"),
        pytest.param({"role": NOT_FOUND}, [("role", 4, "orders-app-role")], id="role"),
        pytest.param({"acl": NOT_FOUND}, [("acl", 9, "orders-app-acl")], id="acl"),
        pytest.param({"users": []}, [("user", 12, "app")], id="user"),
    ],
)
def test_an_object_the_request_names_that_is_gone_refuses_the_delete(
    check_of: CheckOf, changes: dict[str, object], missing: list[tuple[str, int, str]]
) -> None:
    with pytest.raises(expected_exception=ResourceMissingError) as refusal:
        check_of(**changes).ensure_exactly_the_tree(address=ADDRESS, tree=TREE)

    assert [(item.resource_type, item.uid, item.name) for item in refusal.value.resources or []] == missing


def test_a_role_uid_equal_to_an_acl_uid_of_another_database_is_not_ours(check_of: CheckOf) -> None:
    other: StoredDatabase = database_with((9, 4), uid=8, name="billing")

    check_of(other_databases=[other]).ensure_exactly_the_tree(address=ADDRESS, tree=TREE)


@pytest.mark.parametrize(
    argnames=("changes", "error"),
    argvalues=[
        pytest.param(
            {"database": created(stored=database_with((4, 9), name="billing"))},
            ResourceMismatchError,
            id="database-renamed",
        ),
        pytest.param(
            {"database": created(stored=database_with((4, 9)).model_copy(update={"crdt": True}))},
            ResourceMismatchError,
            id="crdb-instance",
        ),
        pytest.param(
            {"acl": created(stored=StoredAcl(uid=9, name="other-acl"))},
            ResourceMismatchError,
            id="acl-renamed",
        ),
        pytest.param(
            {"users": [StoredUser(uid=12, name="app", role_uids=[4, 5])]},
            ResourceMismatchError,
            id="user-roles",
        ),
        pytest.param(
            {"database": created(stored=database_with())},
            ResourceMismatchError,
            id="database-without-the-user-pair",
        ),
        pytest.param(
            {"database": created(stored=database_with((4, 9), (5, 3)))},
            ForeignResourcesError,
            id="foreign-permission",
        ),
        pytest.param(
            {"other_databases": [database_with((6, 9), uid=8, name="billing")]},
            ForeignResourcesError,
            id="acl-used-by-another-database",
        ),
        pytest.param(
            {"role": created(stored=role_on(databases=["8"]))},
            ForeignResourcesError,
            id="role-scoped-to-another-database",
        ),
        pytest.param(
            {"role": created(stored=role_on(databases=[]))},
            ForeignResourcesError,
            id="role-left-by-its-deleted-database",
        ),
        pytest.param(
            {"users": [USER, StoredUser(uid=13, name="intruder", role_uids=[4])]},
            ForeignResourcesError,
            id="another-user-holds-our-role",
        ),
    ],
)
def test_anything_outside_the_tree_refuses_the_delete(
    check_of: CheckOf, changes: dict[str, object], error: type[RedisEnterpriseServicesError]
) -> None:
    with pytest.raises(expected_exception=error) as refusal:
        check_of(**changes).ensure_exactly_the_tree(address=ADDRESS, tree=TREE)

    assert refusal.value.resources


def test_an_unreadable_answer_names_the_cluster_it_came_from(check_of: CheckOf) -> None:
    unreadable: UnreadableClusterResponseError = UnreadableClusterResponseError(message="unreadable")

    with pytest.raises(expected_exception=UnreadableClusterResponseError) as refusal:
        check_of(other_databases=unreadable).ensure_exactly_the_tree(address=ADDRESS, tree=TREE)

    assert refusal.value.cluster is not None and refusal.value.cluster.url == ADDRESS.api_url


GUID: str = "d71cefce-4e31-41fd-b654-37cbb2f39a01"


def collected(*, database: CreatedResource | Exception, crdb_is_gone: bool = False) -> None:
    findings: TreeFindings = TreeFindings(database_name=TREE.name)
    check_with(database=database).collect(
        findings=findings,
        address=ADDRESS,
        tree=TREE,
        crdb_presence=CrdbPresence(guid=GUID, is_gone=crdb_is_gone),
    )
    findings.raise_if_any()


def local_database_of(*, guid: str) -> CreatedResource[StoredDatabase]:
    return created(stored=database_with((4, 9)).model_copy(update={"crdt": True, "crdt_guid": guid}))


def test_a_local_database_of_the_crdb_passes() -> None:
    collected(database=local_database_of(guid=GUID))


def test_a_local_database_of_another_crdb_is_a_mismatch() -> None:
    with pytest.raises(expected_exception=ResourceMismatchError):
        collected(database=local_database_of(guid="other"))


def test_a_local_database_gone_while_its_crdb_exists_is_missing() -> None:
    with pytest.raises(expected_exception=LocalDatabaseMissingError):
        collected(database=NOT_FOUND)


def test_a_local_database_gone_with_its_crdb_is_missing() -> None:
    with pytest.raises(expected_exception=ResourceMissingError):
        collected(database=NOT_FOUND, crdb_is_gone=True)


def test_a_local_database_that_still_answers_after_its_crdb_is_gone_is_a_mismatch() -> None:
    with pytest.raises(expected_exception=ResourceMismatchError):
        collected(database=DATABASE, crdb_is_gone=True)


def test_an_object_found_twice_is_listed_once_with_the_name_that_was_read() -> None:
    findings: TreeFindings = TreeFindings(database_name="orders")
    findings.foreign(cluster_url=ADDRESS.api_url, resource_type=ClusterResourceKind.ROLE, uid=4)
    findings.foreign(
        cluster_url=ADDRESS.api_url, resource_type=ClusterResourceKind.ROLE, uid=4, name="x-role"
    )

    with pytest.raises(expected_exception=ForeignResourcesError) as refusal:
        findings.raise_if_any()

    assert [(item.uid, item.name) for item in refusal.value.resources or []] == [(4, "x-role")]
