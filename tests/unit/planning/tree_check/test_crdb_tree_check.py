from unittest.mock import MagicMock, create_autospec
from uuid import UUID

import pytest
from tests.unit.steps.crdb.conftest import crdbs_returning

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb, CrdbInstance, CrdbInstanceCluster
from redis_enterprise_services.dtos.cluster.crdb_database_config import CrdbDatabaseConfig
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import (
    ClusterRejectedRequestError,
    UnreadableClusterResponseError,
)
from redis_enterprise_services.exceptions.planning import (
    CrdbMembersMismatchError,
    ResourceMismatchError,
    ResourceMissingError,
)
from redis_enterprise_services.models.role_permission import RolePermission
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree, UserTree
from redis_enterprise_services.planning.tree_check.crdb_checks import same_members
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.planning.tree_check.database_tree_check import DatabaseTreeCheck

GUID: str = "d71cefce-4e31-41fd-b654-37cbb2f39a01"
ADDRESSES: list[ClusterAddress] = [
    ClusterAddress(network="net-a", api_url=f"https://cluster-{site}.net-a:9443") for site in ("a", "b")
]
TREE: CrdbTree = CrdbTree(
    crdb_guid=UUID(GUID),
    name="orders",
    sites=[
        SiteTree(cluster="cluster-a.net-a", instance_id=1, db_uid=3),
        SiteTree(cluster="cluster-b.net-a", instance_id=2, db_uid=5),
    ],
)
NOT_FOUND: ClusterRejectedRequestError = ClusterRejectedRequestError(
    message="m", cluster_status_code=404, cluster_error_code="crdb_not_found"
)


def crdb(
    *,
    name: str = "orders",
    instances: list[tuple[int, str, str]] | None = None,
    stored_role_permissions: list[RolePermission] | None = None,
) -> Crdb:
    listed: list[tuple[int, str, str]] = instances or [(1, "a", "3"), (2, "b", "5")]
    return Crdb(
        guid=GUID,
        name=name,
        default_db_config=CrdbDatabaseConfig(),
        instances=[
            CrdbInstance(
                id=instance_id,
                cluster=CrdbInstanceCluster(url=f"https://cluster-{site}.net-a:9443"),
                db_uid=uid,
                db_config=DatabaseFields(roles_permissions=stored_role_permissions or []),
            )
            for instance_id, site, uid in listed
        ],
    )


def local_tree_check() -> MagicMock:
    return create_autospec(spec=DatabaseTreeCheck, instance=True)


def checked(
    *reads: Crdb | Exception, tree: CrdbTree = TREE, database_tree_check: MagicMock | None = None
) -> MagicMock:
    repository: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
    repository.read.side_effect = list(reads)
    database_tree_check = database_tree_check or local_tree_check()
    CrdbTreeCheck(
        crdbs=crdbs_returning(repository),
        database_tree_check=database_tree_check,
    ).ensure_exactly_the_tree(tree=tree, addresses=ADDRESSES)
    return database_tree_check


def test_the_crdb_the_creation_made_passes_and_every_local_tree_is_checked_as_a_crdb_instance() -> None:
    database_tree_check: MagicMock = checked(crdb(), crdb())

    assert [call.kwargs["crdb_presence"].guid for call in database_tree_check.collect.call_args_list] == [
        GUID,
        GUID,
    ]


def test_a_crdb_gone_on_every_site_is_missing_and_carries_its_guid() -> None:
    with pytest.raises(expected_exception=ResourceMissingError) as refusal:
        checked(NOT_FOUND, NOT_FOUND)

    assert [(item.resource_type, item.crdb_guid) for item in refusal.value.resources or []] == [
        ("crdb", GUID)
    ]


def test_a_crdb_gone_on_every_site_still_has_every_local_tree_checked_as_gone() -> None:
    database_tree_check: MagicMock = local_tree_check()
    with pytest.raises(expected_exception=ResourceMissingError):
        checked(NOT_FOUND, NOT_FOUND, database_tree_check=database_tree_check)

    assert [call.kwargs["crdb_presence"].is_gone for call in database_tree_check.collect.call_args_list] == [
        True,
        True,
    ]


@pytest.mark.parametrize(
    argnames=("reads", "error"),
    argvalues=[
        pytest.param((crdb(), NOT_FOUND), CrdbMembersMismatchError, id="gone-on-one-site"),
        pytest.param(
            (crdb(instances=[(1, "a", "3"), (2, "b", "5"), (3, "c", "2")]),) * 2,
            CrdbMembersMismatchError,
            id="a-site-the-request-does-not-name",
        ),
        pytest.param(
            (crdb(instances=[(1, "a", "3"), (4, "b", "5")]),) * 2, CrdbMembersMismatchError, id="other-id"
        ),
        pytest.param((crdb(name="billing"),) * 2, ResourceMismatchError, id="other-name"),
        pytest.param(
            (crdb(instances=[(1, "a", "9"), (2, "b", "5")]),) * 2, ResourceMismatchError, id="other-db-uid"
        ),
    ],
)
def test_a_crdb_that_differs_from_the_request_is_refused(
    reads: tuple[Crdb | Exception, ...], error: type[RedisEnterpriseServicesError]
) -> None:
    with pytest.raises(expected_exception=error):
        checked(*reads)


def test_a_crdb_named_in_an_error_carries_its_guid() -> None:
    with pytest.raises(expected_exception=CrdbMembersMismatchError) as refusal:
        checked(crdb(), NOT_FOUND)

    assert [item.crdb_guid for item in refusal.value.resources or []] == [GUID]


def test_an_unreadable_crdb_answer_names_the_cluster_it_came_from() -> None:
    with pytest.raises(expected_exception=UnreadableClusterResponseError) as refusal:
        checked(crdb(), UnreadableClusterResponseError(message="m"))

    assert refusal.value.cluster is not None and refusal.value.cluster.url == ADDRESSES[1].api_url


def test_a_site_named_twice_does_not_stand_for_two_members() -> None:
    site_a: SiteTree = TREE.sites[0]
    member_a: tuple[int, str] = (site_a.instance_id, ADDRESSES[0].api_url)

    assert not same_members(instances=crdb().instances, members=[member_a, member_a])


USERS: list[UserTree] = [
    UserTree(user_uid=uid, user_name=name, role_uid=uid + 10, role_name=f"{name}-role", acl_uid=uid + 20)
    for uid, name in ((1, "app"), (2, "old"))
]
TREE_WITH_USERS: CrdbTree = TREE.model_copy(
    update={"sites": [site.model_copy(update={"permissions": USERS}) for site in TREE.sites]}
)
ONLY_APP_STORED: list[RolePermission] = [RolePermission(role_uid=11, redis_acl_uid=21)]


def test_role_permissions_the_crdb_stores_that_the_site_tree_does_not_hold_are_refused() -> None:
    stored: list[RolePermission] = [RolePermission(role_uid=4, redis_acl_uid=9)]
    with pytest.raises(expected_exception=ResourceMismatchError):
        checked(crdb(stored_role_permissions=stored), crdb(stored_role_permissions=stored))


def test_a_crdb_that_no_longer_stores_the_role_permission_of_a_user_in_the_request_is_refused() -> None:
    with pytest.raises(expected_exception=ResourceMismatchError):
        checked(
            crdb(stored_role_permissions=ONLY_APP_STORED),
            crdb(stored_role_permissions=ONLY_APP_STORED),
            tree=TREE_WITH_USERS,
        )


def test_a_site_left_out_is_not_read_but_stays_an_expected_member() -> None:
    repository: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
    repository.read.side_effect = [crdb(instances=[(1, "a", "3"), (2, "b", "5")])]
    database_tree_check: MagicMock = local_tree_check()

    CrdbTreeCheck(
        crdbs=crdbs_returning(repository), database_tree_check=database_tree_check
    ).ensure_the_tree_except_on(unread_index=1, tree=TREE, addresses=ADDRESSES)

    assert [call.kwargs["address"] for call in database_tree_check.collect.call_args_list] == ADDRESSES[:1]
