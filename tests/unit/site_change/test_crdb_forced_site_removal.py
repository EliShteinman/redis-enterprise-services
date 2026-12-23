from unittest.mock import MagicMock, create_autospec
from uuid import UUID

import pytest
from tests.unit.planning.site_change.site_change_fixtures import (
    active_active_steps,
    cluster,
    creation_steps,
    permissions_steps,
    step,
)

from redis_enterprise_services.exceptions.planning import ResourceMismatchError
from redis_enterprise_services.operations.results.detached_site import DetachedSite
from redis_enterprise_services.planning.site_change.forced_site_removal_planner import (
    ForcedSiteRemovalPlanner,
)
from redis_enterprise_services.planning.site_change.site_removal_planner import (
    SiteRemoval,
    removal_lock_keys,
)
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree, UserTree
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.planning.tree_check.silent_site_check import SilentSiteCheck
from redis_enterprise_services.saga.plan.step_results import StepResults
from redis_enterprise_services.site_change.crdb_forced_site_removal import (
    CrdbForcedSiteRemoval,
    detached_site_of,
)
from redis_enterprise_services.site_change.requests.force_remove_crdb_site_request import (
    ForceRemoveCrdbSiteRequest,
)
from redis_enterprise_services.steps.crdb.force_remove_crdb_instance import (
    ForceRemoveCrdbInstanceInput,
    ForceRemoveCrdbInstanceStep,
)

APP: UserTree = UserTree(user_uid=8, user_name="app", role_uid=6, role_name="orders-app-role", acl_uid=7)
SITE_A: SiteTree = SiteTree(cluster="cluster-a.net-a", instance_id=1, db_uid=3)
SITE_B: SiteTree = SiteTree(cluster="cluster-b.net-a", instance_id=2, db_uid=5, permissions=[APP])
GUID: str = "d71cefce-4e31-41fd-b654-37cbb2f39a01"
REQUEST: ForceRemoveCrdbSiteRequest = ForceRemoveCrdbSiteRequest(
    crdb=CrdbTree(crdb_guid=UUID(GUID), name="orders", sites=[SITE_A, SITE_B]), cluster="cluster-b.net-a"
)


class Harness:
    def __init__(self) -> None:
        self.tree_check: MagicMock = create_autospec(spec=CrdbTreeCheck, instance=True)
        self.silent_site_check: MagicMock = create_autospec(spec=SilentSiteCheck, instance=True)
        self.command: CrdbForcedSiteRemoval = CrdbForcedSiteRemoval(
            clusters=[cluster(name="a"), cluster(name="b")],
            tree_check=self.tree_check,
            silent_site_check=self.silent_site_check,
            planner=ForcedSiteRemovalPlanner(
                force_remove_instance=step(step_type=ForceRemoveCrdbInstanceStep),
                creation_steps=creation_steps(),
                active_active_steps=active_active_steps(),
                permissions_steps=permissions_steps(),
            ),
        )
        self.prepared: SiteRemoval = self.command.prepare(request=REQUEST)


def test_only_the_leaving_site_is_left_unread_and_checked_for_silence() -> None:
    harness: Harness = Harness()

    harness.command.check_before_start(prepared=harness.prepared)

    assert harness.tree_check.ensure_the_tree_except_on.call_args.kwargs["unread_index"] == 1
    harness.silent_site_check.ensure_silent.assert_called_once_with(
        address=harness.prepared.sites.addresses[1], guid=GUID
    )


def test_a_mismatch_on_another_site_refuses_before_the_silence_is_checked() -> None:
    harness: Harness = Harness()
    harness.tree_check.ensure_the_tree_except_on.side_effect = ResourceMismatchError(message="m")

    with pytest.raises(ResourceMismatchError):
        harness.command.check_before_start(prepared=harness.prepared)

    harness.silent_site_check.ensure_silent.assert_not_called()


def test_no_step_reaches_the_silent_site() -> None:
    harness: Harness = Harness()

    assert [
        planned.key for planned in harness.command.plan(trace_id="t", prepared=harness.prepared).steps
    ] == [
        "cluster-a.net-a/read-database",
        "cluster-a.net-a/read-permissions",
        "read-crdb",
        "remove-instance",
    ]


def test_the_removal_is_sent_to_a_remaining_site_for_the_leaving_instance() -> None:
    harness: Harness = Harness()
    removal: ForceRemoveCrdbInstanceInput = ForceRemoveCrdbInstanceInput.model_validate(
        obj=harness.command.plan(trace_id="t", prepared=harness.prepared)
        .steps[-1]
        .prepare(step_results=StepResults())
        .step_input
    )

    assert (removal.coordinator.api_url, removal.instance_id) == ("https://cluster-a.net-a:9443", 2)


def test_every_site_is_locked_including_the_silent_one() -> None:
    harness: Harness = Harness()

    assert harness.command.plan(trace_id="t", prepared=harness.prepared).lock_keys == removal_lock_keys(
        removal=harness.prepared
    )


def test_the_detached_site_is_the_leaving_site_of_the_request() -> None:
    assert detached_site_of(removal=Harness().prepared) == DetachedSite.model_validate(
        obj=SITE_B.model_dump()
    )
