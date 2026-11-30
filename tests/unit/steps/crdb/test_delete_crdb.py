from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import SecretStr

from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_deletion import CrdbDeletion
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError, CrdbTaskFailedError
from redis_enterprise_services.exceptions.edge import EdgeUnreachableError
from redis_enterprise_services.exceptions.saga import StepNeedsManualInterventionError
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.steps.crdb.delete_crdb import (
    DeleteCrdbInput,
    DeleteCrdbStep,
    DeletedCrdb,
    LocalDatabase,
)

ADDRESS: ClusterAddress = ClusterAddress(network="net-a", api_url="https://cluster-a:9443")
STEP_INPUT: DeleteCrdbInput = DeleteCrdbInput(
    coordinator=ADDRESS,
    guid="d71cefce-4e31-41fd-b654-37cbb2f39a01",
    name="orders",
    task_id="t1",
    local_databases=[LocalDatabase(cluster=ADDRESS, db_uid=3)],
)
NOT_FOUND: ClusterRejectedRequestError = ClusterRejectedRequestError(
    message="m", cluster_status_code=404, cluster_error_code="db_not_found"
)


@pytest.fixture
def deletion() -> MagicMock:
    return create_autospec(spec=CrdbDeletion, instance=True)


@pytest.fixture
def databases() -> MagicMock:
    return create_autospec(spec=RestResourceRepository, instance=True)


@pytest.fixture
def step(deletion: MagicMock, databases: MagicMock) -> DeleteCrdbStep:
    return DeleteCrdbStep(
        crdb_deletion=deletion,
        databases=databases,
        target_resolver=ClusterTargetResolver(
            credentials_by_api_url={
                ADDRESS.api_url: ClusterCredentials(username="a", password=SecretStr("s"))
            }
        ),
    )


@pytest.mark.parametrize(argnames="already_gone", argvalues=[True, False])
def test_the_kept_result_says_whether_the_crdb_was_already_gone(
    step: DeleteCrdbStep, deletion: MagicMock, databases: MagicMock, already_gone: bool
) -> None:
    deletion.delete.return_value = already_gone
    databases.read_created.side_effect = NOT_FOUND
    kept: list[DeletedCrdb] = []

    step.execute(step_input=STEP_INPUT, keep_result=lambda result: kept.append(result))

    assert [result.already_gone for result in kept] == [already_gone]


@pytest.mark.parametrize(argnames=("gone", "found"), argvalues=[(True, True), (False, False)])
def test_an_unknown_outcome_is_done_only_when_the_crdb_is_gone(
    step: DeleteCrdbStep, deletion: MagicMock, databases: MagicMock, gone: bool, found: bool
) -> None:
    deletion.is_gone.return_value = gone
    databases.read_created.side_effect = NOT_FOUND

    outcome: DeletedCrdb | None = step.find_outcome(
        step_input=STEP_INPUT, kept_result=None, keep_result_if_none_kept=lambda result: None
    )

    assert (outcome is not None) == found


@pytest.mark.parametrize(
    argnames=("local_read", "error"),
    argvalues=[
        (NOT_FOUND, StepNeedsManualInterventionError),
        (EdgeUnreachableError(message="relay down"), StepNeedsManualInterventionError),
        (None, CrdbTaskFailedError),
    ],
)
def test_a_failed_delete_task_is_a_clean_failure_only_when_every_local_database_still_exists(
    step: DeleteCrdbStep,
    deletion: MagicMock,
    databases: MagicMock,
    local_read: Exception | None,
    error: type[Exception],
) -> None:
    deletion.delete.side_effect = CrdbTaskFailedError(message="failed", cluster_error_code=None)
    databases.read_created.side_effect = local_read

    with pytest.raises(expected_exception=error):
        step.execute(step_input=STEP_INPUT, keep_result=lambda result: None)


def test_a_deleted_crdb_whose_local_database_is_still_there_needs_an_operator(
    step: DeleteCrdbStep, deletion: MagicMock
) -> None:
    deletion.delete.return_value = False

    with pytest.raises(expected_exception=StepNeedsManualInterventionError):
        step.execute(step_input=STEP_INPUT, keep_result=lambda result: None)


@pytest.mark.parametrize(
    argnames="local_read",
    argvalues=[
        EdgeUnreachableError(message="relay down"),
        ClusterRejectedRequestError(message="m", cluster_status_code=403, cluster_error_code="forbidden"),
    ],
)
def test_a_deleted_crdb_whose_local_database_cannot_be_read_needs_an_operator(
    step: DeleteCrdbStep, deletion: MagicMock, databases: MagicMock, local_read: Exception
) -> None:
    deletion.delete.return_value = False
    databases.read_created.side_effect = local_read

    with pytest.raises(expected_exception=StepNeedsManualInterventionError):
        step.execute(step_input=STEP_INPUT, keep_result=lambda result: None)


def test_an_unknown_outcome_with_the_crdb_gone_still_checks_every_local_database(
    step: DeleteCrdbStep, deletion: MagicMock
) -> None:
    deletion.is_gone.return_value = True

    with pytest.raises(expected_exception=StepNeedsManualInterventionError):
        step.find_outcome(
            step_input=STEP_INPUT, kept_result=None, keep_result_if_none_kept=lambda result: None
        )


def test_a_deleted_crdb_keeps_the_local_databases_it_could_not_see_gone(
    step: DeleteCrdbStep, deletion: MagicMock
) -> None:
    deletion.delete.return_value = False
    kept: list[DeletedCrdb] = []

    with pytest.raises(expected_exception=StepNeedsManualInterventionError):
        step.execute(step_input=STEP_INPUT, keep_result=lambda result: kept.append(result))

    assert [result.local_databases_not_known_gone for result in kept] == [
        [LocalDatabase(cluster=ADDRESS, db_uid=3)]
    ]


def test_a_crdb_found_gone_keeps_the_local_databases_it_could_not_see_gone(
    step: DeleteCrdbStep, deletion: MagicMock
) -> None:
    deletion.is_gone.return_value = True
    kept: list[DeletedCrdb] = []

    with pytest.raises(expected_exception=StepNeedsManualInterventionError):
        step.find_outcome(
            step_input=STEP_INPUT,
            kept_result=None,
            keep_result_if_none_kept=lambda result: kept.append(result),
        )

    assert [result.local_databases_not_known_gone for result in kept] == [
        [LocalDatabase(cluster=ADDRESS, db_uid=3)]
    ]
