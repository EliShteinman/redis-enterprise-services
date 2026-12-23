from unittest.mock import MagicMock, create_autospec

import pytest
from tests.unit.steps.crdb.conftest import CrdbTasksOver, crdbs_returning

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.dtos.steps.removed_instance import RemovedInstance
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError, CrdbTaskFailedError
from redis_enterprise_services.exceptions.saga import StepNeedsManualInterventionError
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.steps.crdb.local_database import LocalDatabase
from redis_enterprise_services.steps.crdb.remove_crdb_instance import (
    RemoveCrdbInstanceInput,
    RemoveCrdbInstanceStep,
)

STEP_INPUT: RemoveCrdbInstanceInput = RemoveCrdbInstanceInput(
    coordinator=ClusterAddress(network="net-a", api_url="https://cluster-a.net-a:9443"),
    guid="g",
    instance_id=2,
    local_database=LocalDatabase(
        cluster=ClusterAddress(network="net-a", api_url="https://cluster-b.net-a:9443"), db_uid=7
    ),
    task_id="t",
)
NOT_FOUND: ClusterRejectedRequestError = ClusterRejectedRequestError(
    message="m", cluster_status_code=404, cluster_error_code="db_not_found"
)


def crdb_with(*, instance_ids: list[int]) -> Crdb:
    return Crdb.model_validate(
        obj={
            "guid": "g",
            "name": "orders",
            "default_db_config": {},
            "instances": [
                {"id": number, "cluster": {"url": f"https://c{number}:9443"}} for number in instance_ids
            ],
        }
    )


class Harness:
    def __init__(self, *, crdb_tasks_over: CrdbTasksOver, instance_ids: list[int], local_gone: bool) -> None:
        self.repository: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
        self.repository.read.return_value = crdb_with(instance_ids=instance_ids)
        self.databases: MagicMock = create_autospec(spec=RestResourceRepository, instance=True)
        if local_gone:
            self.databases.read.side_effect = NOT_FOUND
        repositories: MagicMock = create_autospec(spec=ResourceRepositoryOpener, instance=True)
        repositories.open.return_value = self.databases
        self.task_reads: MagicMock = MagicMock()
        self.task_reads.read_task.return_value = {"status": "finished"}
        self.task_reads.wait_until_finished.return_value = {"status": "finished"}
        self.step: RemoveCrdbInstanceStep = RemoveCrdbInstanceStep(
            crdbs=crdbs_returning(self.repository),
            crdb_tasks=crdb_tasks_over(self.task_reads),
            databases=repositories,
        )
        self.kept: list[RemovedInstance] = []

    def execute(self) -> None:
        self.step.execute(step_input=STEP_INPUT, keep_result=lambda result: self.kept.append(result))


def test_a_member_removed_with_its_local_database_gone_is_kept_as_removed_now(
    crdb_tasks_over: CrdbTasksOver,
) -> None:
    harness: Harness = Harness(crdb_tasks_over=crdb_tasks_over, instance_ids=[1, 2], local_gone=True)

    harness.execute()

    assert harness.kept == [RemovedInstance(instance_id=2, already_gone=False)]


def test_an_instance_that_already_left_is_not_sent_again(crdb_tasks_over: CrdbTasksOver) -> None:
    harness: Harness = Harness(crdb_tasks_over=crdb_tasks_over, instance_ids=[1], local_gone=True)

    harness.execute()

    harness.repository.start_instance_removal.assert_not_called()


def test_a_local_database_left_behind_needs_an_operator(crdb_tasks_over: CrdbTasksOver) -> None:
    harness: Harness = Harness(crdb_tasks_over=crdb_tasks_over, instance_ids=[1, 2], local_gone=False)

    with pytest.raises(StepNeedsManualInterventionError):
        harness.execute()


@pytest.mark.parametrize(
    argnames=("instance_ids", "found"),
    argvalues=[
        pytest.param([1, 2], None, id="still-a-member"),
        pytest.param([1], RemovedInstance(instance_id=2, already_gone=False), id="removed"),
    ],
)
def test_an_unknown_outcome_is_whether_the_instance_is_still_a_member(
    crdb_tasks_over: CrdbTasksOver, instance_ids: list[int], found: RemovedInstance | None
) -> None:
    harness: Harness = Harness(crdb_tasks_over=crdb_tasks_over, instance_ids=instance_ids, local_gone=True)

    assert (
        harness.step.find_outcome(
            step_input=STEP_INPUT, kept_result=None, keep_result_if_none_kept=lambda result: None
        )
        == found
    )


def test_a_failed_removal_after_which_the_instance_left_needs_an_operator(
    crdb_tasks_over: CrdbTasksOver,
) -> None:
    harness: Harness = Harness(crdb_tasks_over=crdb_tasks_over, instance_ids=[1, 2], local_gone=True)
    harness.repository.read.side_effect = [crdb_with(instance_ids=[1, 2]), crdb_with(instance_ids=[1])]
    harness.task_reads.wait_until_finished.side_effect = CrdbTaskFailedError(
        message="failed", cluster_error_code="stop_traffic_failed"
    )

    with pytest.raises(StepNeedsManualInterventionError):
        harness.execute()

    assert harness.kept == [RemovedInstance(instance_id=2, already_gone=False)]
