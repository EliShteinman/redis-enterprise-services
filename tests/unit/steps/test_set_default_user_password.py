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
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError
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


def ignore(*, result: DatabaseFieldsSnapshot) -> None:
    pass


@pytest.fixture
def repository() -> MagicMock:
    return create_autospec(spec=RestDatabaseFieldsRepository, instance=True)


@pytest.fixture
def step(repository: MagicMock) -> SetDefaultUserPasswordStep:
    repositories: MagicMock = create_autospec(spec=DatabaseFieldsRepositoryOpener, instance=True)
    repositories.open.return_value = repository
    return SetDefaultUserPasswordStep(
        repositories=repositories,
        activation_waiter=create_autospec(spec=DatabaseActivationWaiter, instance=True),
    )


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


def test_the_same_password_as_before_is_sent_again(
    repository: MagicMock, step: SetDefaultUserPasswordStep
) -> None:
    repository.read_fields.return_value = showing("new")

    assert outcome_after(step=step, before="new") == showing("new")
    repository.update_fields_if_state_unchanged.assert_called_once()


def test_the_same_password_refused_again_is_not_done(
    repository: MagicMock, step: SetDefaultUserPasswordStep
) -> None:
    repository.read_fields.return_value = showing("new")
    repository.update_fields_if_state_unchanged.side_effect = ClusterRejectedRequestError(
        message="refused", cluster_status_code=409, cluster_error_code="db_busy"
    )

    assert not outcome_after(step=step, before="new")


@pytest.mark.parametrize(argnames="current", argvalues=["new", "written-by-the-undo-of-the-crdb"])
def test_undoing_puts_the_old_password_back_over_any_other(
    repository: MagicMock, step: SetDefaultUserPasswordStep, current: str
) -> None:
    repository.read_fields.return_value = showing(current)

    step.compensate(step_input=STEP_INPUT, result=showing("old"))

    repository.update_fields_if_state_unchanged.assert_called_once_with(
        uid=1, values=showing("old").values, cluster_state_id=7
    )
