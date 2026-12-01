from unittest.mock import MagicMock, call, create_autospec

import pytest
from pydantic import SecretStr

from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.cluster.models import ClusterAddress, ClusterTarget
from redis_enterprise_services.cluster.waiting.polling_action_waiter import PollingActionWaiter
from redis_enterprise_services.exceptions.cluster import UpdateOutcomeUnclearError
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials
from redis_enterprise_services.resources.models import ActionStarted, CreatedResource
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.steps.permissions.update_acl import (
    AclRuleSnapshot,
    UpdateAclInput,
    UpdateAclStep,
)

CREDENTIALS: ClusterCredentials = ClusterCredentials(username="admin", password=SecretStr("secret"))
ADDRESS: ClusterAddress = ClusterAddress(network="local", api_url="https://cluster.local:9443")
TARGET: ClusterTarget = ClusterTarget(
    network=ADDRESS.network, api_url=ADDRESS.api_url, credentials=CREDENTIALS
)
OLD_RULE: str = "+@read ~orders:*"
NEW_RULE: str = "+@all ~orders:*"
STEP_INPUT: UpdateAclInput = UpdateAclInput(cluster=ADDRESS, uid=9, name="orders-app-acl", acl_rule=NEW_RULE)
SNAPSHOT: AclRuleSnapshot = AclRuleSnapshot(uid=9, name="orders-app-acl", old_rule=OLD_RULE)


def acl_holding(*, rule: str) -> CreatedResource:
    return CreatedResource(
        uid=9,
        name="orders-app-acl",
        action_uid=None,
        fields={"uid": 9, "name": "orders-app-acl", "acl": rule},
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
    return create_autospec(spec=PollingActionWaiter, instance=True)


@pytest.fixture
def step(repository: MagicMock, action_waiter: MagicMock) -> UpdateAclStep:
    return UpdateAclStep(
        repository=repository,
        action_waiter=action_waiter,
        target_resolver=ClusterTargetResolver(credentials_by_api_url={ADDRESS.api_url: CREDENTIALS}),
    )


def executed(*, step: UpdateAclStep) -> list[AclRuleSnapshot]:
    kept: list[AclRuleSnapshot] = []
    step.execute(step_input=STEP_INPUT, keep_result=lambda result: kept.append(result))
    return kept


def test_an_acl_that_already_holds_the_rule_is_not_sent(repository: MagicMock, step: UpdateAclStep) -> None:
    repository.read_created.return_value = acl_holding(rule=NEW_RULE)

    executed(step=step)

    repository.start_update.assert_not_called()


def test_a_changed_rule_is_done_only_after_its_action_completed(
    repository: MagicMock, action_waiter: MagicMock, step: UpdateAclStep
) -> None:
    repository.read_created.return_value = acl_holding(rule=OLD_RULE)
    calls: MagicMock = MagicMock()
    calls.attach_mock(mock=repository.start_update, attribute="start_update")
    calls.attach_mock(mock=action_waiter.wait_until_completed, attribute="wait_until_completed")

    assert executed(step=step) == [SNAPSHOT]
    assert calls.mock_calls == [
        call.start_update(target=TARGET, uid=9, values={"acl": NEW_RULE}),
        call.wait_until_completed(target=TARGET, action_uid="a1"),
    ]


@pytest.mark.parametrize(
    argnames=("held_rule", "restored"),
    argvalues=[
        pytest.param(NEW_RULE, [call(target=TARGET, uid=9, values={"acl": OLD_RULE})], id="new-rule-held"),
        pytest.param(OLD_RULE, [], id="old-rule-held"),
    ],
)
def test_the_undo_puts_the_old_rule_back_only_over_the_new_one(
    repository: MagicMock, step: UpdateAclStep, held_rule: str, restored: list[object]
) -> None:
    repository.read_created.return_value = acl_holding(rule=held_rule)

    step.compensate(step_input=STEP_INPUT, result=SNAPSHOT)

    assert repository.start_update.call_args_list == restored


def test_the_undo_of_an_acl_holding_neither_rule_is_unclear(
    repository: MagicMock, step: UpdateAclStep
) -> None:
    repository.read_created.return_value = acl_holding(rule="+@write ~other:*")

    with pytest.raises(expected_exception=UpdateOutcomeUnclearError):
        step.compensate(step_input=STEP_INPUT, result=SNAPSHOT)


def test_a_lost_answer_with_the_new_rule_held_sends_it_again_and_waits(
    repository: MagicMock, action_waiter: MagicMock, step: UpdateAclStep
) -> None:
    repository.read_created.return_value = acl_holding(rule=NEW_RULE)

    found: AclRuleSnapshot | None = step.find_outcome(
        step_input=STEP_INPUT, kept_result=SNAPSHOT, keep_result_if_none_kept=ignore_found
    )

    assert (found, repository.start_update.call_args, action_waiter.wait_until_completed.call_args) == (
        SNAPSHOT,
        call(target=TARGET, uid=9, values={"acl": NEW_RULE}),
        call(target=TARGET, action_uid="a1"),
    )
