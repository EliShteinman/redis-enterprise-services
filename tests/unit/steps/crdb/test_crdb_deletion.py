from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import SecretStr
from tests.unit.steps.crdb.conftest import CrdbTasksOver

from redis_enterprise_services.cluster.models import ClusterTarget
from redis_enterprise_services.crdbs.crdb_deletion import CrdbDeletion
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError, CrdbTaskFailedError
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials

GUID: str = "d71cefce-4e31-41fd-b654-37cbb2f39a01"
TASK_ID: str = "16a0c036-6d3a-4ad0-9352-a56108ea8138"
COORDINATOR: ClusterTarget = ClusterTarget(
    network="net-a",
    api_url="https://cluster-a:9443",
    credentials=ClusterCredentials(username="admin", password=SecretStr("secret")),
)
NOT_FOUND: ClusterRejectedRequestError = ClusterRejectedRequestError(
    message="m", cluster_status_code=404, cluster_error_code="crdb_not_found"
)
TASK_FAILED: CrdbTaskFailedError = CrdbTaskFailedError(message="failed", cluster_error_code="not_found")


class DeletionHarness:
    def __init__(self, *, crdb_tasks_over: CrdbTasksOver) -> None:
        self.repository: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
        self.task_waiter: MagicMock = MagicMock()
        self.deletion: CrdbDeletion = CrdbDeletion(
            repository=self.repository, crdb_tasks=crdb_tasks_over(self.task_waiter)
        )

    def delete(self) -> bool:
        return self.deletion.delete(coordinator=COORDINATOR, guid=GUID, task_id=TASK_ID)


@pytest.fixture
def harness(crdb_tasks_over: CrdbTasksOver) -> DeletionHarness:
    return DeletionHarness(crdb_tasks_over=crdb_tasks_over)


def test_a_crdb_that_reads_404_is_already_gone_and_no_delete_is_sent(harness: DeletionHarness) -> None:
    harness.repository.ensure_exists.side_effect = NOT_FOUND

    assert (harness.delete(), harness.repository.start_deletion.called) == (True, False)


def test_a_crdb_whose_delete_answers_404_is_already_gone(harness: DeletionHarness) -> None:
    harness.repository.start_deletion.side_effect = NOT_FOUND

    assert (harness.delete(), harness.task_waiter.wait_until_finished.called) == (True, False)


def test_a_crdb_deleted_by_its_task_is_not_already_gone(harness: DeletionHarness) -> None:
    assert harness.delete() is False


def test_a_failed_task_on_a_crdb_that_is_gone_since_means_it_was_already_gone(
    harness: DeletionHarness,
) -> None:
    harness.repository.ensure_exists.side_effect = [MagicMock(), NOT_FOUND]
    harness.task_waiter.wait_until_finished.side_effect = TASK_FAILED

    assert harness.delete() is True


def test_a_failed_task_on_a_crdb_that_still_exists_fails(harness: DeletionHarness) -> None:
    harness.task_waiter.wait_until_finished.side_effect = TASK_FAILED

    with pytest.raises(expected_exception=CrdbTaskFailedError):
        harness.delete()


def test_a_failed_task_whose_crdb_cannot_be_read_again_stays_a_failed_task(harness: DeletionHarness) -> None:
    harness.repository.ensure_exists.side_effect = [
        None,
        ClusterRejectedRequestError(message="m", cluster_status_code=403, cluster_error_code="forbidden"),
    ]
    harness.task_waiter.wait_until_finished.side_effect = TASK_FAILED

    with pytest.raises(expected_exception=CrdbTaskFailedError):
        harness.delete()
