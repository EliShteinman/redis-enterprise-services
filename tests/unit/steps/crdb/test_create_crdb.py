from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import JsonValue
from tests.unit.steps.crdb.conftest import CrdbTasksOver, crdbs_returning

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.steps.created_crdb import CreatedCrdb
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import (
    ClusterRejectedRequestError,
    CrdbLeftoverUnknownError,
    CrdbTaskFailedError,
    CrdbTaskTimeoutError,
    UnreadableClusterResponseError,
)
from redis_enterprise_services.exceptions.cluster_client import ClusterClientUnreachableError
from redis_enterprise_services.exceptions.saga import StepNeedsManualInterventionError
from redis_enterprise_services.steps.crdb.create_crdb import CreateCrdbInput, CreateCrdbStep

GUID: str = "d71cefce-4e31-41fd-b654-37cbb2f39a01"
STEP_INPUT: CreateCrdbInput = CreateCrdbInput(
    coordinator=ClusterAddress(network="net-a", api_url="https://cluster-a:9443"),
    members=[
        ClusterAddress(network="net-a", api_url="https://cluster-a:9443"),
        ClusterAddress(network="net-a", api_url="https://cluster-b:9443"),
    ],
    database=DatabaseToCreate(name="orders", memory_size=104857600, default_user_password="secret"),
    settings=CrdbCreationSettings(causal_consistency=False, encryption=False, compression=3),
    task_id="16a0c036-6d3a-4ad0-9352-a56108ea8138",
)
NOT_FOUND: ClusterRejectedRequestError = ClusterRejectedRequestError(
    message="m", cluster_status_code=404, cluster_error_code="not_found"
)


class StepHarness:
    def __init__(self, *, crdb_tasks_over: CrdbTasksOver) -> None:
        self.repository: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
        self.task_reads: MagicMock = MagicMock()
        self.kept: list[CreatedCrdb] = []
        self.step: CreateCrdbStep = CreateCrdbStep(
            crdbs=crdbs_returning(self.repository),
            crdb_tasks=crdb_tasks_over(self.task_reads),
        )

    def find_outcome_with_task(self, *, task: JsonValue | Exception) -> CreatedCrdb | None:
        if isinstance(task, Exception):
            self.task_reads.read_task.side_effect = task
        else:
            self.task_reads.read_task.return_value = task
        return self.step.find_outcome(
            step_input=STEP_INPUT,
            kept_result=None,
            keep_result_if_none_kept=self.keep,
        )

    def keep(self, result: CreatedCrdb) -> None:
        self.kept.append(result)


@pytest.fixture
def harness(crdb_tasks_over: CrdbTasksOver) -> StepHarness:
    return StepHarness(crdb_tasks_over=crdb_tasks_over)


def test_a_creation_is_started_with_the_settings_of_its_input(harness: StepHarness) -> None:
    harness.task_reads.wait_until_finished.return_value = {"status": "finished", "crdb_guid": GUID}

    harness.step.execute(step_input=STEP_INPUT, keep_result=harness.keep)

    assert harness.repository.start_creation.call_args.kwargs["settings"] == STEP_INPUT.settings


def test_a_finished_creation_keeps_the_guid_of_its_task(harness: StepHarness) -> None:
    harness.task_reads.wait_until_finished.return_value = {"status": "finished", "crdb_guid": GUID}

    harness.step.execute(step_input=STEP_INPUT, keep_result=harness.keep)

    assert harness.kept == [CreatedCrdb(guid=GUID)]


def test_a_creation_whose_task_never_arrived_left_nothing(harness: StepHarness) -> None:
    harness.repository.list_crdb_names.return_value = set()

    assert harness.find_outcome_with_task(task=NOT_FOUND) is None


def failed_task_harness(*, harness: StepHarness, crdb_names: set[str]) -> StepHarness:
    harness.repository.list_crdb_names.return_value = crdb_names
    harness.task_reads.wait_until_finished.side_effect = CrdbTaskFailedError(
        message="failed", cluster_error_code=None
    )
    return harness


def test_a_creation_whose_task_failed_is_a_certain_failure(harness: StepHarness) -> None:
    with pytest.raises(expected_exception=CrdbTaskFailedError):
        failed_task_harness(harness=harness, crdb_names=set()).find_outcome_with_task(
            task={"status": "failed"}
        )


def test_a_failed_creation_that_left_a_crdb_of_its_name_needs_manual_intervention(
    harness: StepHarness,
) -> None:
    failed_task_harness(harness=harness, crdb_names={"orders"})

    with pytest.raises(expected_exception=StepNeedsManualInterventionError):
        harness.step.execute(step_input=STEP_INPUT, keep_result=harness.keep)


@pytest.mark.parametrize(
    argnames="read_error",
    argvalues=[
        ClusterClientUnreachableError(message="no answer"),
        ClusterRejectedRequestError(message="refused", cluster_status_code=403, cluster_error_code=None),
    ],
)
def test_a_failed_creation_whose_leftovers_cannot_be_read_has_an_unknown_outcome(
    harness: StepHarness, read_error: RedisEnterpriseServicesError
) -> None:
    failed_task_harness(harness=harness, crdb_names=set())
    harness.repository.list_crdb_names.side_effect = read_error

    with pytest.raises(expected_exception=CrdbLeftoverUnknownError):
        harness.step.execute(step_input=STEP_INPUT, keep_result=harness.keep)


def test_a_creation_whose_task_finished_is_found_by_our_task_id(harness: StepHarness) -> None:
    found: CreatedCrdb | None = harness.find_outcome_with_task(task={"status": "finished", "crdb_guid": GUID})

    assert found == CreatedCrdb(guid=GUID)


def test_a_creation_whose_task_is_still_running_is_waited_for(harness: StepHarness) -> None:
    harness.task_reads.wait_until_finished.return_value = {"status": "finished", "crdb_guid": GUID}

    assert harness.find_outcome_with_task(task={"status": "started"}) == CreatedCrdb(guid=GUID)


def test_a_creation_whose_task_outlives_the_wait_is_not_cancelled_but_left_unknown(
    harness: StepHarness,
) -> None:
    harness.task_reads.wait_until_finished.side_effect = CrdbTaskTimeoutError(message="still started")

    with pytest.raises(expected_exception=CrdbTaskTimeoutError):
        harness.find_outcome_with_task(task={"status": "started"})


def test_deleting_a_crdb_that_is_already_gone_is_done(harness: StepHarness) -> None:
    harness.repository.start_deletion.side_effect = NOT_FOUND

    harness.step.compensate(step_input=STEP_INPUT, result=CreatedCrdb(guid=GUID))

    harness.task_reads.wait_until_finished.assert_not_called()


def test_a_creation_sent_again_joins_the_task_that_already_reached_the_cluster(harness: StepHarness) -> None:
    harness.repository.start_creation.side_effect = ClusterRejectedRequestError(
        message="m", cluster_status_code=406, cluster_error_code="job_exists"
    )
    harness.task_reads.wait_until_finished.return_value = {"status": "finished", "crdb_guid": GUID}

    harness.step.execute(step_input=STEP_INPUT, keep_result=harness.keep)

    assert harness.kept == [CreatedCrdb(guid=GUID)]


def test_a_task_without_a_status_is_an_unreadable_answer(harness: StepHarness) -> None:
    with pytest.raises(expected_exception=UnreadableClusterResponseError):
        harness.find_outcome_with_task(task={"crdb_guid": GUID})


def test_an_unknown_task_with_a_crdb_of_that_name_needs_manual_intervention(harness: StepHarness) -> None:
    harness.repository.list_crdb_names.return_value = {"orders"}

    with pytest.raises(expected_exception=StepNeedsManualInterventionError):
        harness.find_outcome_with_task(task=NOT_FOUND)
