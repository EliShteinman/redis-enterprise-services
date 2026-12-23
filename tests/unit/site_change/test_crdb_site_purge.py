from unittest.mock import MagicMock, create_autospec
from uuid import UUID

from tests.unit.planning.site_change.site_change_fixtures import cluster, step

from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.operations.results.detached_site import DetachedSite, DetachedUser
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import SingleSiteDeletionPlanner
from redis_enterprise_services.planning.site_change.site_purge_planner import (
    SitePurge,
    SitePurgePlanner,
    purge_lock_keys,
)
from redis_enterprise_services.planning.tree_check.detached_site_check import DetachedSiteCheck
from redis_enterprise_services.planning.user_resources import UserResourceNaming
from redis_enterprise_services.saga.plan.step_results import StepResults
from redis_enterprise_services.site_change.crdb_site_purge import CrdbSitePurge
from redis_enterprise_services.site_change.requests.purge_crdb_site_request import PurgeCrdbSiteRequest
from redis_enterprise_services.steps.crdb.purge_crdb_instance import (
    PurgeCrdbInstanceInput,
    PurgeCrdbInstanceStep,
)
from redis_enterprise_services.steps.delete_database import DeleteDatabaseStep
from redis_enterprise_services.steps.delete_resource import DeleteResourceStep

GUID: str = "d71cefce-4e31-41fd-b654-37cbb2f39a01"
DETACHED: DetachedSite = DetachedSite(
    cluster="cluster-b.net-a",
    instance_id=2,
    db_uid=5,
    permissions=[
        DetachedUser(user_uid=8, user_name="app", role_uid=6, role_name="orders-app-role", acl_uid=7)
    ],
)
REQUEST: PurgeCrdbSiteRequest = PurgeCrdbSiteRequest.model_validate(
    obj={"crdb_guid": GUID, "name": "orders", "site": DETACHED.model_dump()}
)


class Harness:
    def __init__(self) -> None:
        self.check: MagicMock = create_autospec(spec=DetachedSiteCheck, instance=True)
        self.command: CrdbSitePurge = CrdbSitePurge(
            clusters=[cluster(name="a"), cluster(name="b")],
            detached_site_check=self.check,
            planner=SitePurgePlanner(
                purge_instance=step(step_type=PurgeCrdbInstanceStep),
                deletion_planner=SingleSiteDeletionPlanner(
                    delete_database=step(step_type=DeleteDatabaseStep),
                    delete_user=step(step_type=DeleteResourceStep),
                    delete_role=step(step_type=DeleteResourceStep),
                    delete_acl=step(step_type=DeleteResourceStep),
                    resource_naming=UserResourceNaming(settings=UserResourcesSettings.load()),
                ),
            ),
        )
        self.prepared: SitePurge = self.command.prepare(request=REQUEST)


def test_the_detached_site_of_a_forced_removal_is_the_site_of_the_purge() -> None:
    assert REQUEST.site.model_dump() == DETACHED.model_dump()


def test_the_crdb_is_purged_before_its_users_are_deleted() -> None:
    harness: Harness = Harness()

    assert [
        planned.key for planned in harness.command.plan(trace_id="t", prepared=harness.prepared).steps
    ] == [
        "purge-instance",
        "cluster-b.net-a/delete-user/app",
        "cluster-b.net-a/delete-role/app",
        "cluster-b.net-a/delete-acl/app",
    ]


def test_the_purge_is_sent_to_the_detached_site_for_its_instance_and_database() -> None:
    harness: Harness = Harness()
    purge: PurgeCrdbInstanceInput = PurgeCrdbInstanceInput.model_validate(
        obj=harness.command.plan(trace_id="t", prepared=harness.prepared)
        .steps[0]
        .prepare(step_results=StepResults())
        .step_input
    )

    assert (purge.local_database.cluster.api_url, purge.instance_id, purge.local_database.db_uid) == (
        "https://cluster-b.net-a:9443",
        2,
        5,
    )


def test_the_purge_locks_its_cluster() -> None:
    harness: Harness = Harness()

    assert harness.command.plan(trace_id="t", prepared=harness.prepared).lock_keys == purge_lock_keys(
        purge=harness.prepared
    )


def test_the_site_is_checked_to_be_detached_before_anything_runs() -> None:
    harness: Harness = Harness()

    harness.command.check_before_start(prepared=harness.prepared)

    harness.check.ensure_detached.assert_called_once_with(
        address=harness.prepared.site.address, site=REQUEST.site, guid=str(UUID(GUID)), database_name="orders"
    )
