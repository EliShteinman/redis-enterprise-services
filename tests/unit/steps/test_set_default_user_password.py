from unittest.mock import MagicMock, create_autospec

import pytest

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.databases.database_activation_waiter import DatabaseActivationWaiter
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.databases.rest_database_fields_repository import RestDatabaseFieldsRepository
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.exceptions.base import ClusterErrorDetails, RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import (
    ClusterRejectedRequestError,
    DatabaseActivationTimeoutError,
    SamePasswordUnconfirmedError,
    UnreadableClusterResponseError,
)
from redis_enterprise_services.exceptions.cluster_client import (
    ClusterClientRejectedResponseError,
    ClusterClientTimeoutError,
)
from redis_enterprise_services.steps.set_default_user_password import SetDefaultUserPasswordStep
from redis_enterprise_services.steps.update_database import UpdateDatabaseInput


def showing(password: str) -> DatabaseFieldsSnapshot:
    return DatabaseFieldsSnapshot(
        values=DatabaseFields(authentication_redis_pass=password), cluster_state_id=7
    )


STEP_INPUT: UpdateDatabaseInput = UpdateDatabaseInput(
    cluster=ClusterAddress(network="local", api_url="https://cluster.local:9443"),
    uid=1,
    values=showing("new").values,
)

NOT_ACTIVE: DatabaseActivationTimeoutError = DatabaseActivationTimeoutError(message="not active")


def ignore(*, result: DatabaseFieldsSnapshot) -> None:
    pass


@pytest.fixture
def repository() -> MagicMock:
    return create_autospec(spec=RestDatabaseFieldsRepository, instance=True)


@pytest.fixture
def activation_waiter() -> MagicMock:
    return create_autospec(spec=DatabaseActivationWaiter, instance=True)


@pytest.fixture
def step(repository: MagicMock, activation_waiter: MagicMock) -> SetDefaultUserPasswordStep:
    repositories: MagicMock = create_autospec(spec=DatabaseFieldsRepositoryOpener, instance=True)
    repositories.open.return_value = repository
    return SetDefaultUserPasswordStep(repositories=repositories, activation_waiter=activation_waiter)


def outcome_after(*, step: SetDefaultUserPasswordStep, before: str) -> DatabaseFieldsSnapshot | None:
    return step.find_outcome(
        step_input=STEP_INPUT, kept_result=showing(before), keep_result_if_none_kept=ignore
    )


def test_a_changed_password_proves_the_failed_attempt_arrived(
    repository: MagicMock, step: SetDefaultUserPasswordStep
) -> None:
    repository.read_fields.return_value = showing("new")

    assert outcome_after(step=step, before="old") == showing("old")
    repository.update_fields_if_state_unchanged.assert_not_called()


def test_the_same_password_as_before_is_no_proof(
    repository: MagicMock, step: SetDefaultUserPasswordStep
) -> None:
    repository.read_fields.return_value = showing("new")

    assert not outcome_after(step=step, before="new")


def refused(*, status: int) -> ClusterRejectedRequestError:
    return ClusterRejectedRequestError(message="refused", cluster_status_code=status, cluster_error_code=None)


@pytest.mark.parametrize(
    argnames=("before", "failure", "raised"),
    argvalues=[
        pytest.param("new", refused(status=500), SamePasswordUnconfirmedError, id="same_unanswered"),
        pytest.param(
            "new", ClusterClientTimeoutError(message="lost"), SamePasswordUnconfirmedError, id="same_lost"
        ),
        pytest.param("new", refused(status=400), ClusterRejectedRequestError, id="same_refused"),
        pytest.param(
            "new",
            UnreadableClusterResponseError(message="unreadable"),
            SamePasswordUnconfirmedError,
            id="same_unreadable",
        ),
        pytest.param(
            "new",
            ClusterClientRejectedResponseError(message="refused", cluster_status_code=400),
            ClusterClientRejectedResponseError,
            id="same_refused_behind_the_cluster_client",
        ),
        pytest.param("old", refused(status=500), ClusterRejectedRequestError, id="another_unanswered"),
    ],
)
def test_only_an_unanswered_change_to_the_same_password_may_be_sent_again(
    repository: MagicMock,
    step: SetDefaultUserPasswordStep,
    before: str,
    failure: RedisEnterpriseServicesError,
    raised: type[RedisEnterpriseServicesError],
) -> None:
    repository.read_fields.return_value = showing(before)
    repository.update_fields_if_state_unchanged.side_effect = failure

    with pytest.raises(expected_exception=raised):
        step.execute(step_input=STEP_INPUT, keep_result=ignore)


def test_an_unanswered_change_keeps_the_error_code_of_the_cluster(
    repository: MagicMock, step: SetDefaultUserPasswordStep
) -> None:
    repository.read_fields.return_value = showing("new")
    repository.update_fields_if_state_unchanged.side_effect = ClusterRejectedRequestError(
        message="refused", cluster_status_code=500, cluster_error_code="internal"
    )

    with pytest.raises(expected_exception=SamePasswordUnconfirmedError) as raised:
        step.execute(step_input=STEP_INPUT, keep_result=ignore)

    assert raised.value.cluster == ClusterErrorDetails(error_code="internal")


def test_the_same_password_that_was_taken_gets_a_second_wait_and_is_not_sent_again(
    repository: MagicMock, activation_waiter: MagicMock, step: SetDefaultUserPasswordStep
) -> None:
    repository.read_fields.return_value = showing("new")
    activation_waiter.wait_until_active.side_effect = [NOT_ACTIVE, showing("new")]

    step.execute(step_input=STEP_INPUT, keep_result=ignore)

    repository.update_fields_if_state_unchanged.assert_called_once()


@pytest.mark.parametrize(
    argnames=("second_wait", "raised"),
    argvalues=[
        pytest.param(NOT_ACTIVE, DatabaseActivationTimeoutError, id="still_not_active"),
        pytest.param(
            ClusterClientTimeoutError(message="lost"), SamePasswordUnconfirmedError, id="reads_were_lost"
        ),
    ],
)
def test_a_failed_second_wait_is_sent_again_only_when_its_reads_were_lost(
    repository: MagicMock,
    activation_waiter: MagicMock,
    step: SetDefaultUserPasswordStep,
    second_wait: RedisEnterpriseServicesError,
    raised: type[RedisEnterpriseServicesError],
) -> None:
    repository.read_fields.return_value = showing("new")
    activation_waiter.wait_until_active.side_effect = [NOT_ACTIVE, second_wait]

    with pytest.raises(expected_exception=raised):
        step.execute(step_input=STEP_INPUT, keep_result=ignore)


@pytest.mark.parametrize(argnames="current", argvalues=["new", "written-by-the-undo-of-the-crdb"])
def test_undoing_puts_the_old_password_back_over_any_other(
    repository: MagicMock, step: SetDefaultUserPasswordStep, current: str
) -> None:
    repository.read_fields.return_value = showing(current)

    step.compensate(step_input=STEP_INPUT, result=showing("old"))

    repository.update_fields_if_state_unchanged.assert_called_once_with(
        uid=1, values=showing("old").values, cluster_state_id=7
    )
