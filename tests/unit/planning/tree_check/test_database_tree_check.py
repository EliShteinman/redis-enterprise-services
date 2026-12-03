from collections.abc import Callable
from typing import Any
from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import JsonValue

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.composition.resource_kinds import ResourceKinds
from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.consts.resource_apis import ACL_API, DATABASE_API, ROLE_API, USER_API
from redis_enterprise_services.dtos.cluster.cluster_objects import ClusterObject, CreatedResource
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
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, UserTree
from redis_enterprise_services.planning.tree_check.database_tree_check import DatabaseTreeCheck
from redis_enterprise_services.planning.tree_check.tree_findings import TreeFindings
from redis_enterprise_services.planning.tree_check.whole_tree_findings import WholeTreeFindings
from redis_enterprise_services.planning.user_resources import UserResourceNaming
from redis_enterprise_services.resources.resource_kind import ResourceKind
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.steps.cluster_resources import ClusterResourcesOpener

ADDRESS: ClusterAddress = ClusterAddress(network="local", api_url="https://cluster-a.net-a:9443")
TREE: DatabaseTree = DatabaseTree(
    db_uid=7,
    name="orders",
    permissions=[UserTree(user_uid=12, user_name="app", role_uid=4, role_name="orders-app-role", acl_uid=9)],
)
NOT_FOUND: ClusterRejectedRequestError = ClusterRejectedRequestError(
    message="m", cluster_status_code=404, cluster_error_code="not_found"
)


def created(*, uid: int, name: str, fields: dict[str, JsonValue] | None = None) -> CreatedResource:
    return CreatedResource(
        uid=uid, name=name, action_uid=None, fields={"uid": uid, "name": name, **(fields or {})}
    )


def repository(
    *, read: CreatedResource | Exception | None = None, listed: list[ClusterObject] | None = None
) -> MagicMock:
    mock: MagicMock = create_autospec(spec=RestResourceRepository, instance=True)
    if isinstance(read, Exception):
        mock.read_created.side_effect = read
    else:
        mock.read_created.return_value = read
    mock.list_objects.return_value = listed or []
    return mock


DATABASE_PERMISSIONS: dict[str, JsonValue] = {"roles_permissions": [{"role_uid": 4, "redis_acl_uid": 9}]}
DATABASE: CreatedResource = created(uid=7, name="orders", fields=DATABASE_PERMISSIONS)
ROLE: CreatedResource = created(
    uid=4, name="orders-app-role", fields={"resources": [{"type": "db", "uids": ["7"]}]}
)
ACL: CreatedResource = created(uid=9, name="orders-app-acl")
USER: ClusterObject = created(uid=12, name="app", fields={"role_uids": [4]})

LEFT_ROLE: CreatedResource = created(
    uid=4, name="orders-app-role", fields={"resources": [{"type": "db", "uids": []}]}
)

type CheckOf = Callable[..., DatabaseTreeCheck]


def cluster_with(
    *,
    database: CreatedResource | Exception = DATABASE,
    other_databases: list[ClusterObject] | None = None,
    role: CreatedResource | Exception = ROLE,
    acl: CreatedResource | Exception = ACL,
    users: list[ClusterObject] | None = None,
) -> MagicMock:
    repositories: dict[str, MagicMock] = {
        DATABASE_API.collection_path: repository(read=database, listed=other_databases),
        ACL_API.collection_path: repository(read=acl),
        ROLE_API.collection_path: repository(read=role),
        USER_API.collection_path: repository(listed=[USER] if users is None else users),
    }
    cluster: MagicMock = MagicMock()
    cluster.connection.api_url = ADDRESS.api_url

    def of_kind(*, kind: ResourceKind[Any]) -> MagicMock:
        return repositories[kind.api.collection_path]

    cluster.of_kind.side_effect = of_kind
    return cluster


def check_on(cluster: MagicMock) -> DatabaseTreeCheck:
    clusters: MagicMock = create_autospec(spec=ClusterResourcesOpener, instance=True)
    clusters.open.return_value = cluster
    kinds: ResourceKinds = ResourceKinds(default_tags=[])
    return DatabaseTreeCheck(
        databases=kinds.database,
        acls=kinds.acl,
        roles=kinds.role,
        users=kinds.user,
        resource_naming=UserResourceNaming(settings=UserResourcesSettings.load()),
        clusters=clusters,
    )


@pytest.fixture
def check_of() -> CheckOf:
    def check(
        *,
        database: CreatedResource | Exception = DATABASE,
        other_databases: list[ClusterObject] | None = None,
        role: CreatedResource | Exception = ROLE,
        acl: CreatedResource | Exception = ACL,
        users: list[ClusterObject] | None = None,
    ) -> DatabaseTreeCheck:
        return check_on(
            cluster_with(database=database, other_databases=other_databases, role=role, acl=acl, users=users)
        )

    return check


def test_the_tree_the_creation_made_passes(check_of: CheckOf) -> None:
    check_of().ensure_only_the_tree(address=ADDRESS, tree=TREE)


def test_a_database_and_a_role_left_by_a_stopped_delete_pass(check_of: CheckOf) -> None:
    check_of(database=NOT_FOUND, role=LEFT_ROLE, acl=NOT_FOUND).ensure_only_the_tree(
        address=ADDRESS, tree=TREE
    )


def test_a_role_uid_equal_to_an_acl_uid_of_another_database_is_not_ours(check_of: CheckOf) -> None:
    other: ClusterObject = created(
        uid=8, name="billing", fields={"roles_permissions": [{"role_uid": 9, "redis_acl_uid": 4}]}
    )

    check_of(other_databases=[other]).ensure_only_the_tree(address=ADDRESS, tree=TREE)


@pytest.mark.parametrize(
    argnames="checked",
    argvalues=[
        pytest.param(
            {"database": created(uid=7, name="orders", fields={"roles_permissions": [{"role_uid": 4}]})},
            id="own-database-item-without-acl",
        ),
        pytest.param(
            {"database": created(uid=7, name="orders", fields={"roles_permissions": "oops"})},
            id="own-database-not-a-list",
        ),
        pytest.param(
            {
                "other_databases": [
                    created(
                        uid=8,
                        name="billing",
                        fields={"roles_permissions": [{"role_uid": "x", "redis_acl_uid": 9}]},
                    )
                ]
            },
            id="other-database-item-unreadable",
        ),
    ],
)
def test_a_permission_list_that_cannot_be_read_refuses_the_delete(
    check_of: CheckOf, checked: dict[str, Any]
) -> None:
    with pytest.raises(expected_exception=UnreadableClusterResponseError):
        check_of(**checked).ensure_only_the_tree(address=ADDRESS, tree=TREE)


@pytest.mark.parametrize(
    argnames=("changes", "error"),
    argvalues=[
        pytest.param(
            {"database": created(uid=7, name="billing")}, ResourceMismatchError, id="database-renamed"
        ),
        pytest.param(
            {"database": created(uid=7, name="orders", fields={"crdt": True})},
            ResourceMismatchError,
            id="crdb-instance",
        ),
        pytest.param({"acl": created(uid=9, name="other-acl")}, ResourceMismatchError, id="acl-renamed"),
        pytest.param(
            {"users": [created(uid=12, name="app", fields={"role_uids": [4, 5]})]},
            ResourceMismatchError,
            id="user-roles",
        ),
        pytest.param(
            {
                "database": created(
                    uid=7, name="orders", fields={"roles_permissions": [{"role_uid": 5, "redis_acl_uid": 3}]}
                )
            },
            ForeignResourcesError,
            id="foreign-permission",
        ),
        pytest.param(
            {
                "other_databases": [
                    created(
                        uid=8,
                        name="billing",
                        fields={"roles_permissions": [{"role_uid": 6, "redis_acl_uid": 9}]},
                    )
                ]
            },
            ForeignResourcesError,
            id="acl-used-by-another-database",
        ),
        pytest.param(
            {
                "role": created(
                    uid=4, name="orders-app-role", fields={"resources": [{"type": "db", "uids": ["8"]}]}
                )
            },
            ForeignResourcesError,
            id="role-scoped-to-another-database",
        ),
        pytest.param(
            {"users": [USER, created(uid=13, name="intruder", fields={"role_uids": [4]})]},
            ForeignResourcesError,
            id="another-user-holds-our-role",
        ),
    ],
)
def test_anything_outside_the_tree_refuses_the_delete(
    check_of: CheckOf, changes: dict[str, object], error: type[RedisEnterpriseServicesError]
) -> None:
    with pytest.raises(expected_exception=error) as refusal:
        check_of(**changes).ensure_only_the_tree(address=ADDRESS, tree=TREE)

    assert refusal.value.resources


def test_an_unreadable_answer_names_the_cluster_it_came_from(check_of: CheckOf) -> None:
    other: ClusterObject = created(
        uid=8, name="billing", fields={"roles_permissions": [{"role_uid": "x", "redis_acl_uid": 9}]}
    )

    with pytest.raises(expected_exception=UnreadableClusterResponseError) as refusal:
        check_of(other_databases=[other]).ensure_only_the_tree(address=ADDRESS, tree=TREE)

    assert refusal.value.cluster is not None and refusal.value.cluster.url == ADDRESS.api_url


GUID: str = "d71cefce-4e31-41fd-b654-37cbb2f39a01"


def collected(*, database: CreatedResource | Exception, crdb_is_gone: bool = False) -> None:
    cluster: MagicMock = cluster_with(database=database)
    findings: TreeFindings = TreeFindings(database_name=TREE.name)
    check_on(cluster).collect(
        findings=findings, cluster=cluster, tree=TREE, crdb_guid=GUID, crdb_is_gone=crdb_is_gone
    )
    findings.raise_if_any()


def test_a_local_database_of_the_crdb_passes() -> None:
    collected(
        database=created(
            uid=7, name="orders", fields={"crdt": True, "crdt_guid": GUID, **DATABASE_PERMISSIONS}
        )
    )


def test_a_local_database_of_another_crdb_is_a_mismatch() -> None:
    with pytest.raises(expected_exception=ResourceMismatchError):
        collected(database=created(uid=7, name="orders", fields={"crdt": True, "crdt_guid": "other"}))


def test_a_local_database_gone_while_its_crdb_exists_is_missing() -> None:
    with pytest.raises(expected_exception=LocalDatabaseMissingError):
        collected(database=NOT_FOUND)


def test_a_local_database_that_still_answers_after_its_crdb_is_gone_is_a_mismatch() -> None:
    with pytest.raises(expected_exception=ResourceMismatchError):
        collected(database=created(uid=7, name="orders"), crdb_is_gone=True)


def test_an_object_found_twice_is_listed_once_with_the_name_that_was_read() -> None:
    findings: TreeFindings = TreeFindings(database_name="orders")
    findings.foreign(cluster_url=ADDRESS.api_url, resource_type=ClusterResourceKind.ROLE, uid=4)
    findings.foreign(
        cluster_url=ADDRESS.api_url, resource_type=ClusterResourceKind.ROLE, uid=4, name="x-role"
    )

    with pytest.raises(expected_exception=ForeignResourcesError) as refusal:
        findings.raise_if_any()

    assert [(item.uid, item.name) for item in refusal.value.resources or []] == [(4, "x-role")]


@pytest.mark.parametrize(
    argnames=("changes", "error"),
    argvalues=[
        pytest.param({"database": NOT_FOUND}, ResourceMissingError, id="database-gone"),
        pytest.param({"role": NOT_FOUND}, ResourceMissingError, id="role-gone"),
        pytest.param({"acl": NOT_FOUND}, ResourceMissingError, id="acl-gone"),
        pytest.param({"users": []}, ResourceMissingError, id="user-gone"),
        pytest.param(
            {"database": created(uid=7, name="orders", fields={"roles_permissions": []})},
            ResourceMismatchError,
            id="pair-gone",
        ),
        pytest.param({"role": LEFT_ROLE}, ForeignResourcesError, id="role-scope-emptied"),
    ],
)
def test_an_update_refuses_a_tree_the_cluster_no_longer_holds_whole(
    check_of: CheckOf, changes: dict[str, object], error: type[RedisEnterpriseServicesError]
) -> None:
    with pytest.raises(expected_exception=error):
        check_of(**changes).ensure_the_whole_tree(address=ADDRESS, tree=TREE, kept_user_names={"app"})


def test_an_update_lists_exactly_what_is_missing(check_of: CheckOf) -> None:
    with pytest.raises(expected_exception=ResourceMissingError) as refusal:
        check_of(acl=NOT_FOUND).ensure_the_whole_tree(address=ADDRESS, tree=TREE, kept_user_names={"app"})

    assert [
        (item.cluster_url, item.resource_type, item.uid, item.name) for item in refusal.value.resources or []
    ] == [(ADDRESS.api_url, ClusterResourceKind.ACL, 9, "orders-app-acl")]


def test_an_update_skips_the_objects_already_gone_of_a_user_it_removes(check_of: CheckOf) -> None:
    check_of(
        database=created(uid=7, name="orders", fields={"roles_permissions": []}),
        role=NOT_FOUND,
        acl=NOT_FOUND,
        users=[],
    ).ensure_the_whole_tree(address=ADDRESS, tree=TREE, kept_user_names=set())


def test_an_update_calls_a_lost_local_database_of_the_crdb_missing() -> None:
    cluster: MagicMock = cluster_with(database=NOT_FOUND)
    findings: WholeTreeFindings = WholeTreeFindings(database_name=TREE.name, kept_user_names={"app"})
    check_on(cluster).collect(
        findings=findings, cluster=cluster, tree=TREE, crdb_guid=GUID, crdb_is_gone=False
    )

    with pytest.raises(expected_exception=ResourceMissingError):
        findings.raise_if_any()
