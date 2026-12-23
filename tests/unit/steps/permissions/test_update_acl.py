from unittest.mock import MagicMock, call, create_autospec

import pytest

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.dtos.cluster.cluster_objects import AclRule, ActionStarted, CreatedResource
from redis_enterprise_services.dtos.cluster.stored_objects import StoredAcl
from redis_enterprise_services.dtos.steps.acl_rule_snapshot import AclRuleSnapshot
from redis_enterprise_services.exceptions.cluster import UpdateOutcomeUnclearError
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener
from redis_enterprise_services.resources.resource_update_waiter import ResourceUpdateWaiter
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.steps.permissions.update_acl import UpdateAclInput, UpdateAclStep

ADDRESS: ClusterAddress = ClusterAddress(network="local", api_url="https://cluster.local:9443")
OLD_RULE: str = "+@read ~orders:*"
NEW_RULE: str = "+@all ~orders:*"
STEP_INPUT: UpdateAclInput = UpdateAclInput(cluster=ADDRESS, uid=9, name="orders-app-acl", acl_rule=NEW_RULE)
SNAPSHOT: AclRuleSnapshot = AclRuleSnapshot(uid=9, name="orders-app-acl", old_rule=OLD_RULE)


def acl_holding(*, rule: str) -> CreatedResource:
    return CreatedResource(
        uid=9,
        name="orders-app-acl",
        action_uid=None,
        fields=StoredAcl(uid=9, name="orders-app-acl", acl=rule),
    )


def ignore_found(*, result: AclRuleSnapshot) -> None:
    pass


@pytest.fixture
def repository() -> MagicMock:
    repository: MagicMock = create_autospec(spec=RestResourceRepository, instance=True)
    repository.start_update.return_value = ActionStarted(action_uid="a1")
    return repository


@pytest.fixture
def action_waiter() -> MagicMock:
    return create_autospec(spec=ResourceUpdateWaiter, instance=True)


@pytest.fixture
def step(repository: MagicMock, action_waiter: MagicMock) -> UpdateAclStep:
    repositories: MagicMock = create_autospec(spec=ResourceRepositoryOpener, instance=True)
    repositories.open.return_value = repository
    return UpdateAclStep(
        repositories=repositories,
        update_waiter=action_waiter,
    )


def executed(*, step: UpdateAclStep) -> list[AclRuleSnapshot]:
    kept: list[AclRuleSnapshot] = []
    step.execute(step_input=STEP_INPUT, keep_result=lambda result: kept.append(result))
    return kept


def test_an_acl_that_already_holds_the_rule_is_not_sent(repository: MagicMock, step: UpdateAclStep) -> None:
    repository.read.return_value = acl_holding(rule=NEW_RULE)

    executed(step=step)

    repository.start_update.assert_not_called()


def test_a_changed_rule_is_done_only_after_its_action_completed(
    repository: MagicMock, action_waiter: MagicMock, step: UpdateAclStep
) -> None:
    repository.read.return_value = acl_holding(rule=OLD_RULE)
    calls: MagicMock = MagicMock()
    calls.attach_mock(mock=repository.start_update, attribute="start_update")
    calls.attach_mock(mock=action_waiter.wait_for_pending_update, attribute="wait_for_pending_update")

    assert executed(step=step) == [SNAPSHOT]
    assert calls.mock_calls == [
        call.start_update(uid=9, change=AclRule(acl=NEW_RULE)),
        call.wait_for_pending_update(cluster=ADDRESS, action_uid="a1"),
    ]


@pytest.mark.parametrize(
    argnames=("held_rule", "restored"),
    argvalues=[
        pytest.param(NEW_RULE, [call(uid=9, change=AclRule(acl=OLD_RULE))], id="new-rule-held"),
        pytest.param(OLD_RULE, [], id="old-rule-held"),
    ],
)
def test_the_undo_puts_the_old_rule_back_only_over_the_new_one(
    repository: MagicMock, step: UpdateAclStep, held_rule: str, restored: list[object]
) -> None:
    repository.read.return_value = acl_holding(rule=held_rule)

    step.compensate(step_input=STEP_INPUT, result=SNAPSHOT)

    assert repository.start_update.call_args_list == restored


def test_the_undo_of_an_acl_holding_neither_rule_is_unclear(
    repository: MagicMock, step: UpdateAclStep
) -> None:
    repository.read.return_value = acl_holding(rule="+@write ~other:*")

    with pytest.raises(expected_exception=UpdateOutcomeUnclearError):
        step.compensate(step_input=STEP_INPUT, result=SNAPSHOT)


def test_a_lost_answer_with_the_new_rule_held_sends_it_again_and_waits(
    repository: MagicMock, action_waiter: MagicMock, step: UpdateAclStep
) -> None:
    repository.read.return_value = acl_holding(rule=NEW_RULE)

    found: AclRuleSnapshot | None = step.find_outcome(
        step_input=STEP_INPUT, kept_result=SNAPSHOT, keep_result_if_none_kept=ignore_found
    )

    assert (found, repository.start_update.call_args, action_waiter.wait_for_pending_update.call_args) == (
        SNAPSHOT,
        call(uid=9, change=AclRule(acl=NEW_RULE)),
        call(cluster=ADDRESS, action_uid="a1"),
    )
