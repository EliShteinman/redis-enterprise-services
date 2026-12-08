from unittest.mock import MagicMock, create_autospec

import pytest
from tests.unit.steps.crdb.conftest import CrdbTasksOver, crdbs_returning

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_deletion import CrdbDeletion
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError, CrdbTaskFailedError

GUID: str = "d71cefce-4e31-41fd-b654-37cbb2f39a01"
TASK_ID: str = "16a0c036-6d3a-4ad0-9352-a56108ea8138"
COORDINATOR: ClusterAddress = ClusterAddress(network="net-a", api_url="https://cluster-a:9443")
NOT_FOUND: ClusterRejectedRequestError = ClusterRejectedRequestError(
    message="m", cluster_status_code=404, cluster_error_code="crdb_not_found"
)
TASK_FAILED: CrdbTaskFailedError = CrdbTaskFailedError(message="failed", cluster_error_code="not_found")


class DeletionHarness:
    def __init__(self, *, crdb_tasks_over: CrdbTasksOver) -> None:
        self.repository: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
        self.task_reads: MagicMock = MagicMock()
        self.task_reads.wait_until_finished.return_value = {"status": "finished"}
        self.deletion: CrdbDeletion = CrdbDeletion(
            crdbs=crdbs_returning(self.repository), crdb_tasks=crdb_tasks_over(self.task_reads)
        )

    def delete(self) -> bool:
        return self.deletion.delete(coordinator=COORDINATOR, guid=GUID, task_id=TASK_ID)


@pytest.fixture
def harness(crdb_tasks_over: CrdbTasksOver) -> DeletionHarness:
    return DeletionHarness(crdb_tasks_over=crdb_tasks_over)


def test_a_crdb_that_reads_404_is_already_gone_and_no_delete_is_sent(harness: DeletionHarness) -> None:
    harness.repository.raise_if_missing.side_effect = NOT_FOUND

    assert (harness.delete(), harness.repository.start_deletion.called) == (True, False)


def test_a_crdb_whose_delete_answers_404_is_already_gone(harness: DeletionHarness) -> None:
    harness.repository.start_deletion.side_effect = NOT_FOUND

    assert (harness.delete(), harness.task_reads.wait_until_finished.called) == (True, False)


def test_a_crdb_deleted_by_its_task_is_not_already_gone(harness: DeletionHarness) -> None:
    assert harness.delete() is False


def test_a_failed_task_on_a_crdb_that_is_gone_since_is_a_delete_done_now(harness: DeletionHarness) -> None:
    harness.repository.raise_if_missing.side_effect = [MagicMock(), NOT_FOUND]
    harness.task_reads.wait_until_finished.side_effect = TASK_FAILED

    assert harness.delete() is False


def test_a_failed_task_on_a_crdb_that_still_exists_fails(harness: DeletionHarness) -> None:
    harness.task_reads.wait_until_finished.side_effect = TASK_FAILED

    with pytest.raises(expected_exception=CrdbTaskFailedError):
        harness.delete()


def test_a_failed_task_whose_crdb_cannot_be_read_again_stays_a_failed_task(harness: DeletionHarness) -> None:
    harness.repository.raise_if_missing.side_effect = [
        None,
        ClusterRejectedRequestError(message="m", cluster_status_code=403, cluster_error_code="forbidden"),
    ]
    harness.task_reads.wait_until_finished.side_effect = TASK_FAILED

    with pytest.raises(expected_exception=CrdbTaskFailedError):
        harness.delete()
