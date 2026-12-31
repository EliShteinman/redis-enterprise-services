from unittest.mock import MagicMock, create_autospec

import pytest
from tests.unit.steps.crdb.conftest import CrdbTasksOver, crdbs_returning

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.dtos.steps.removed_instance import RemovedInstance
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError, CrdbTaskFailedError
from redis_enterprise_services.exceptions.saga import StepNeedsManualInterventionError
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.steps.crdb.local_database import LocalDatabase
from redis_enterprise_services.steps.crdb.purge_crdb_instance import (
    PurgeCrdbInstanceInput,
    PurgeCrdbInstanceStep,
)

STEP_INPUT: PurgeCrdbInstanceInput = PurgeCrdbInstanceInput(
    guid="g",
    instance_id=2,
    local_database=LocalDatabase(
        cluster=ClusterAddress(network="net-a", api_url="https://cluster-b.net-a:9443"), db_uid=7
    ),
    task_id="t",
)
GONE: ClusterRejectedRequestError = ClusterRejectedRequestError(
    message="m", cluster_status_code=404, cluster_error_code="not_found"
)
PURGED_NOW: RemovedInstance = RemovedInstance(instance_id=2, already_gone=False)


class Harness:
    def __init__(
        self,
        *,
        crdb_tasks_over: CrdbTasksOver,
        crdb_reads: list[Exception | None],
        database_reads: list[Exception | None],
    ) -> None:
        self.repository: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
        self.repository.raise_if_missing.side_effect = crdb_reads
        databases: MagicMock = create_autospec(spec=RestResourceRepository, instance=True)
        databases.read.side_effect = database_reads
        repositories: MagicMock = create_autospec(spec=ResourceRepositoryOpener, instance=True)
        repositories.open.return_value = databases
        self.task_reads: MagicMock = MagicMock()
        self.task_reads.read_task.return_value = {"status": "finished"}
        self.task_reads.wait_until_finished.return_value = {"status": "finished"}
        self.step: PurgeCrdbInstanceStep = PurgeCrdbInstanceStep(
            crdbs=crdbs_returning(self.repository),
            crdb_tasks=crdb_tasks_over(self.task_reads),
            databases=repositories,
        )
        self.kept: list[RemovedInstance] = []

    def execute(self) -> None:
        self.step.execute(step_input=STEP_INPUT, keep_result=lambda result: self.kept.append(result))


def test_a_purge_that_removed_the_crdb_and_its_database_is_kept(crdb_tasks_over: CrdbTasksOver) -> None:
    harness: Harness = Harness(
        crdb_tasks_over=crdb_tasks_over, crdb_reads=[None, GONE], database_reads=[None, GONE]
    )

    harness.execute()

    assert harness.kept == [PURGED_NOW]


def test_a_purged_site_is_not_purged_again(crdb_tasks_over: CrdbTasksOver) -> None:
    harness: Harness = Harness(crdb_tasks_over=crdb_tasks_over, crdb_reads=[GONE], database_reads=[GONE])

    harness.execute()

    harness.repository.start_purge.assert_not_called()


def test_a_local_database_left_behind_needs_an_operator(crdb_tasks_over: CrdbTasksOver) -> None:
    harness: Harness = Harness(
        crdb_tasks_over=crdb_tasks_over, crdb_reads=[None, GONE], database_reads=[None, None]
    )

    with pytest.raises(StepNeedsManualInterventionError):
        harness.execute()


def test_a_failed_purge_that_changed_nothing_is_a_failure(crdb_tasks_over: CrdbTasksOver) -> None:
    harness: Harness = Harness(
        crdb_tasks_over=crdb_tasks_over, crdb_reads=[None, None], database_reads=[None, None]
    )
    harness.task_reads.wait_until_finished.side_effect = CrdbTaskFailedError(
        message="failed", cluster_error_code="cant_purge_non_local"
    )

    with pytest.raises(CrdbTaskFailedError):
        harness.execute()


@pytest.mark.parametrize(
    argnames=("read", "found"),
    argvalues=[pytest.param(None, None, id="still-there"), pytest.param(GONE, PURGED_NOW, id="purged")],
)
def test_an_unknown_outcome_is_whether_the_site_is_purged(
    crdb_tasks_over: CrdbTasksOver, read: Exception | None, found: RemovedInstance | None
) -> None:
    harness: Harness = Harness(crdb_tasks_over=crdb_tasks_over, crdb_reads=[read], database_reads=[read])

    assert (
        harness.step.find_outcome(
            step_input=STEP_INPUT, kept_result=None, keep_result_if_none_kept=lambda result: None
        )
        == found
    )


def test_a_finished_purge_that_removed_nothing_needs_an_operator(crdb_tasks_over: CrdbTasksOver) -> None:
    harness: Harness = Harness(
        crdb_tasks_over=crdb_tasks_over, crdb_reads=[None, None], database_reads=[None, None]
    )

    with pytest.raises(expected_exception=StepNeedsManualInterventionError, match="still there"):
        harness.execute()
