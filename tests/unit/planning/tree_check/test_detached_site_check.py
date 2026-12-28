from unittest.mock import MagicMock, create_autospec

import pytest
from tests.unit.planning.site_change.site_change_fixtures import cluster

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError
from redis_enterprise_services.exceptions.cluster_client import ClusterClientTimeoutError
from redis_enterprise_services.exceptions.planning import (
    CrdbMembersMismatchError,
    NoMatchingClusterError,
    ResourceMismatchError,
    ResourceMissingError,
)
from redis_enterprise_services.planning.spec.database_tree import SiteTree
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.planning.tree_check.database_tree_check import DatabaseTreeCheck
from redis_enterprise_services.planning.tree_check.detached_site_check import DetachedSiteCheck

type Answer = Crdb | RedisEnterpriseServicesError

SITE: SiteTree = SiteTree(cluster="cluster-b.net-a", instance_id=2, db_uid=5)
GONE: ClusterRejectedRequestError = ClusterRejectedRequestError(
    message="m", cluster_status_code=404, cluster_error_code="crdb_not_found"
)


def url_of(site: str) -> str:
    return f"https://cluster-{site}.net-a:9443"


def crdb(**instances: int) -> Crdb:
    return Crdb.model_validate(
        obj={
            "guid": "g",
            "name": "orders",
            "default_db_config": {},
            "instances": [
                {"id": instance_id, "cluster": {"url": url_of(site)}, "db_uid": "5" if site == "b" else None}
                for site, instance_id in instances.items()
            ],
        }
    )


def check(
    *,
    on_the_site: Answer,
    on_the_other: Answer,
    on_the_third: Answer = GONE,
    site: SiteTree = SITE,
    database_tree_check: MagicMock | None = None,
) -> None:
    answers: dict[str, Answer] = {
        url_of("b"): on_the_site,
        url_of("a"): on_the_other,
        url_of("c"): on_the_third,
    }

    def repository_at(*, address: ClusterAddress) -> MagicMock:
        repository: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
        repository.read.side_effect = [answers[address.api_url]]
        return repository

    crdbs: MagicMock = create_autospec(spec=CrdbRepositoryOpener, instance=True)
    crdbs.open.side_effect = repository_at
    DetachedSiteCheck(
        clusters=[cluster(name="a"), cluster(name="b"), cluster(name="c")],
        crdbs=crdbs,
        crdb_tree_check=CrdbTreeCheck(
            crdbs=crdbs,
            database_tree_check=database_tree_check or create_autospec(spec=DatabaseTreeCheck, instance=True),
        ),
    ).ensure_detached(
        address=ClusterAddress(network="net-a", api_url=url_of("b")),
        site=site,
        guid="g",
        database_name="orders",
    )


def test_a_site_another_member_no_longer_lists_is_detached() -> None:
    check(on_the_site=crdb(a=1, b=2), on_the_other=crdb(a=1))


def test_one_member_that_confirms_is_enough_when_another_lost_the_crdb() -> None:
    check(on_the_site=crdb(a=1, b=2, c=3), on_the_other=crdb(a=1, c=3), on_the_third=GONE)


def test_the_objects_of_the_site_are_checked_too() -> None:
    database_tree_check: MagicMock = create_autospec(spec=DatabaseTreeCheck, instance=True)

    check(on_the_site=crdb(a=1, b=2), on_the_other=crdb(a=1), database_tree_check=database_tree_check)

    database_tree_check.collect.assert_called_once()


def test_every_other_member_is_asked() -> None:
    with pytest.raises(expected_exception=CrdbMembersMismatchError):
        check(on_the_site=crdb(a=1, b=2, c=3), on_the_other=crdb(a=1, c=3), on_the_third=crdb(a=1, b=2, c=3))


@pytest.mark.parametrize(
    argnames=("on_the_site", "on_the_other", "error"),
    argvalues=[
        pytest.param(crdb(a=1, b=2), crdb(a=1, b=2), CrdbMembersMismatchError, id="still-a-member"),
        pytest.param(crdb(a=1, b=2), crdb(a=1, b=3), CrdbMembersMismatchError, id="added-back-with-a-new-id"),
        pytest.param(crdb(a=1, b=2), GONE, CrdbMembersMismatchError, id="nobody-confirms-the-removal"),
        pytest.param(crdb(b=2), GONE, CrdbMembersMismatchError, id="the-only-member"),
        pytest.param(
            crdb(a=1, b=2),
            ClusterClientTimeoutError(message="m"),
            ClusterClientTimeoutError,
            id="other-silent",
        ),
        pytest.param(crdb(d=1, b=2), GONE, NoMatchingClusterError, id="other-not-configured"),
        pytest.param(GONE, GONE, ResourceMissingError, id="already-purged"),
    ],
)
def test_a_site_that_may_still_be_a_member_is_not_purged(
    on_the_site: Answer, on_the_other: Answer, error: type[RedisEnterpriseServicesError]
) -> None:
    with pytest.raises(expected_exception=error):
        check(on_the_site=on_the_site, on_the_other=on_the_other)


def test_a_site_that_holds_another_database_than_the_request_is_refused() -> None:
    with pytest.raises(expected_exception=ResourceMismatchError):
        check(on_the_site=crdb(a=1, b=2), on_the_other=crdb(a=1), site=SITE.model_copy(update={"db_uid": 9}))
