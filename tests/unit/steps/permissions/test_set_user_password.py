from unittest.mock import MagicMock, create_autospec

import pytest

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.dtos.cluster.cluster_objects import ActionStarted
from redis_enterprise_services.dtos.steps.password_set import PasswordSet
from redis_enterprise_services.exceptions.cluster import ClusterActionTimeoutError
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener
from redis_enterprise_services.resources.resource_update_waiter import ResourceUpdateWaiter
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.steps.permissions.set_user_password import (
    SetUserPasswordInput,
    SetUserPasswordStep,
)

ADDRESS: ClusterAddress = ClusterAddress(network="local", api_url="https://cluster.local:9443")
PASSWORD: str = "N3w-Passw0rd"
STEP_INPUT: SetUserPasswordInput = SetUserPasswordInput(
    cluster=ADDRESS, uid=12, name="app", password=PASSWORD
)


def ignore_found(*, result: PasswordSet) -> None:
    pass


@pytest.fixture
def action_waiter() -> MagicMock:
    return create_autospec(spec=ResourceUpdateWaiter, instance=True)


@pytest.fixture
def step(action_waiter: MagicMock) -> SetUserPasswordStep:
    repository: MagicMock = create_autospec(spec=RestResourceRepository, instance=True)
    repository.start_update.return_value = ActionStarted(action_uid="a1")
    repositories: MagicMock = create_autospec(spec=ResourceRepositoryOpener, instance=True)
    repositories.open.return_value = repository
    return SetUserPasswordStep(
        repositories=repositories,
        update_waiter=action_waiter,
    )


def executed(*, step: SetUserPasswordStep) -> list[PasswordSet]:
    kept: list[PasswordSet] = []
    step.execute(step_input=STEP_INPUT, keep_result=lambda result: kept.append(result))
    return kept


def test_nothing_is_kept_when_the_action_does_not_complete(
    action_waiter: MagicMock, step: SetUserPasswordStep
) -> None:
    kept: list[PasswordSet] = []
    action_waiter.wait_for_pending_update.side_effect = ClusterActionTimeoutError(message="slow")

    with pytest.raises(expected_exception=ClusterActionTimeoutError):
        step.execute(step_input=STEP_INPUT, keep_result=lambda result: kept.append(result))

    assert kept == []


def test_the_kept_result_holds_no_password(step: SetUserPasswordStep) -> None:
    assert PASSWORD not in executed(step=step)[0].model_dump_json()


def test_without_a_kept_result_the_password_is_not_known_to_be_set(step: SetUserPasswordStep) -> None:
    assert (
        step.find_outcome(step_input=STEP_INPUT, kept_result=None, keep_result_if_none_kept=ignore_found)
        is None
    )
