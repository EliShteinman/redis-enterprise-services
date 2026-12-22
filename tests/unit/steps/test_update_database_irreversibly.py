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
from redis_enterprise_services.steps.update_database import UpdateDatabaseInput
from redis_enterprise_services.steps.update_database_irreversibly import UpdateDatabaseIrreversiblyStep

ADDRESS: ClusterAddress = ClusterAddress(network="local", api_url="https://cluster.local:9443")
NEW_VALUES: DatabaseFields = DatabaseFields(shards_count=4)
BEFORE: DatabaseFieldsSnapshot = DatabaseFieldsSnapshot(
    values=DatabaseFields(shards_count=2), cluster_state_id=7
)
STEP_INPUT: UpdateDatabaseInput = UpdateDatabaseInput(cluster=ADDRESS, uid=1, values=NEW_VALUES)


@pytest.fixture
def repository() -> MagicMock:
    repository: MagicMock = create_autospec(spec=RestDatabaseFieldsRepository, instance=True)
    repository.read_fields.return_value = BEFORE
    return repository


@pytest.fixture
def step(repository: MagicMock) -> UpdateDatabaseIrreversiblyStep:
    repositories: MagicMock = create_autospec(spec=DatabaseFieldsRepositoryOpener, instance=True)
    repositories.open.return_value = repository
    return UpdateDatabaseIrreversiblyStep(
        repositories=repositories,
        activation_waiter=create_autospec(spec=DatabaseActivationWaiter, instance=True),
    )


def test_a_refused_update_keeps_no_result_so_the_changes_before_it_are_undone(
    repository: MagicMock, step: UpdateDatabaseIrreversiblyStep
) -> None:
    kept: list[DatabaseFieldsSnapshot] = []
    repository.update_fields_if_state_unchanged.side_effect = ClusterRejectedRequestError(
        message="refused", cluster_status_code=406, cluster_error_code="requires_asm_scaling"
    )

    with pytest.raises(expected_exception=ClusterRejectedRequestError):
        step.execute(step_input=STEP_INPUT, keep_result=lambda result: kept.append(result))

    assert kept == []


def test_an_accepted_update_keeps_a_result_before_waiting_so_a_later_failure_is_not_undone(
    step: UpdateDatabaseIrreversiblyStep,
) -> None:
    kept: list[DatabaseFieldsSnapshot] = []

    step.execute(step_input=STEP_INPUT, keep_result=lambda result: kept.append(result))

    assert kept == [BEFORE]
