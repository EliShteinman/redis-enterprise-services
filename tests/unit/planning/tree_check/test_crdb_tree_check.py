from unittest.mock import MagicMock, create_autospec
from uuid import UUID

import pytest
from tests.unit.steps.crdb.conftest import crdbs_returning

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb, CrdbInstance, CrdbInstanceCluster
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
from redis_enterprise_services.planning.role_permissions import RolePermission
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree, UserTree
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck, same_members
from redis_enterprise_services.planning.tree_check.database_tree_check import DatabaseTreeCheck
from redis_enterprise_services.steps.cluster_resources import ClusterResourcesOpener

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
        default_db_config={},
        instances=[
            CrdbInstance(
                id=instance_id,
                cluster=CrdbInstanceCluster(url=f"https://cluster-{site}.net-a:9443"),
                db_uid=uid,
                db_config={
                    "roles_permissions": [
                        permission.model_dump() for permission in stored_role_permissions or []
                    ]
                },
            )
            for instance_id, site, uid in listed
        ],
    )


def opened_at_addresses() -> MagicMock:
    clusters: MagicMock = create_autospec(spec=ClusterResourcesOpener, instance=True)

    def opened(*, address: ClusterAddress) -> MagicMock:
        cluster: MagicMock = MagicMock()
        cluster.connection.api_url = address.api_url
        return cluster

    clusters.open.side_effect = opened
    return clusters


def checked(*reads: Crdb | Exception) -> MagicMock:
    repository: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
    repository.read.side_effect = list(reads)
    database_tree_check: MagicMock = create_autospec(spec=DatabaseTreeCheck, instance=True)
    CrdbTreeCheck(
        crdbs=crdbs_returning(repository),
        database_tree_check=database_tree_check,
        clusters=opened_at_addresses(),
    ).ensure_only_the_tree(tree=TREE, addresses=ADDRESSES)
    return database_tree_check


def test_the_crdb_the_creation_made_passes_and_every_local_tree_is_checked_as_a_crdb_instance() -> None:
    database_tree_check: MagicMock = checked(crdb(), crdb())

    assert [call.kwargs["crdb_guid"] for call in database_tree_check.collect.call_args_list] == [GUID, GUID]


def test_a_crdb_gone_on_every_site_passes_and_only_the_children_are_checked() -> None:
    database_tree_check: MagicMock = checked(NOT_FOUND, NOT_FOUND)

    assert [call.kwargs["crdb_is_gone"] for call in database_tree_check.collect.call_args_list] == [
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
def test_a_crdb_that_differs_from_the_request_refuses_the_delete(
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


def checked_whole(
    *reads: Crdb | Exception, tree: CrdbTree = TREE, kept_user_names: set[str] | None = None
) -> None:
    repository: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
    repository.read.side_effect = list(reads)
    CrdbTreeCheck(
        crdbs=crdbs_returning(repository),
        database_tree_check=create_autospec(spec=DatabaseTreeCheck, instance=True),
        clusters=opened_at_addresses(),
    ).ensure_the_whole_tree(tree=tree, addresses=ADDRESSES, kept_user_names=kept_user_names or set())


USERS: list[UserTree] = [
    UserTree(user_uid=uid, user_name=name, role_uid=uid + 10, role_name=f"{name}-role", acl_uid=uid + 20)
    for uid, name in ((1, "app"), (2, "old"))
]
TREE_WITH_USERS: CrdbTree = TREE.model_copy(
    update={"sites": [site.model_copy(update={"permissions": USERS}) for site in TREE.sites]}
)
ONLY_APP_STORED: list[RolePermission] = [RolePermission(role_uid=11, redis_acl_uid=21)]


def test_an_update_refuses_a_crdb_gone_on_every_site() -> None:
    with pytest.raises(expected_exception=ResourceMissingError):
        checked_whole(NOT_FOUND, NOT_FOUND)


def test_an_update_refuses_role_permissions_the_crdb_stores_that_the_site_tree_does_not_hold() -> None:
    stored: list[RolePermission] = [RolePermission(role_uid=4, redis_acl_uid=9)]
    with pytest.raises(expected_exception=ResourceMismatchError):
        checked_whole(crdb(stored_role_permissions=stored), crdb(stored_role_permissions=stored))


def test_an_update_passes_when_the_crdb_no_longer_stores_the_role_permission_of_a_user_it_removes() -> None:
    checked_whole(
        crdb(stored_role_permissions=ONLY_APP_STORED),
        crdb(stored_role_permissions=ONLY_APP_STORED),
        tree=TREE_WITH_USERS,
        kept_user_names={"app"},
    )


def test_an_update_refuses_a_crdb_that_no_longer_stores_the_role_permission_of_a_user_it_keeps() -> None:
    with pytest.raises(expected_exception=ResourceMismatchError):
        checked_whole(
            crdb(stored_role_permissions=ONLY_APP_STORED),
            crdb(stored_role_permissions=ONLY_APP_STORED),
            tree=TREE_WITH_USERS,
            kept_user_names={"app", "old"},
        )
