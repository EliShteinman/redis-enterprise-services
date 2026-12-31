from unittest.mock import MagicMock, create_autospec

import pytest
from tests.unit.steps.crdb.conftest import CrdbTasksOver, crdbs_returning

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.dtos.steps.removed_instance import RemovedInstance
from redis_enterprise_services.exceptions.cluster import CrdbTaskFailedError
from redis_enterprise_services.steps.crdb.force_remove_crdb_instance import (
    ForceRemoveCrdbInstanceInput,
    ForceRemoveCrdbInstanceStep,
)

STEP_INPUT: ForceRemoveCrdbInstanceInput = ForceRemoveCrdbInstanceInput(
    coordinator=ClusterAddress(network="net-a", api_url="https://cluster-a.net-a:9443"),
    guid="g",
    instance_id=2,
    task_id="t",
)
REMOVED_NOW: RemovedInstance = RemovedInstance(instance_id=2, already_gone=False)
ALREADY_LEFT: RemovedInstance = RemovedInstance(instance_id=2, already_gone=True)
TASK_FAILED: CrdbTaskFailedError = CrdbTaskFailedError(message="failed", cluster_error_code="no_instance")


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


MEMBER: Crdb = crdb_with(instance_ids=[1, 2])
LEFT: Crdb = crdb_with(instance_ids=[1])


class Harness:
    def __init__(self, *, crdb_tasks_over: CrdbTasksOver, reads: list[Crdb]) -> None:
        self.repository: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
        self.repository.read.side_effect = reads
        self.task_reads: MagicMock = MagicMock()
        self.task_reads.read_task.return_value = {"status": "finished"}
        self.task_reads.wait_until_finished.return_value = {"status": "finished"}
        self.step: ForceRemoveCrdbInstanceStep = ForceRemoveCrdbInstanceStep(
            crdbs=crdbs_returning(self.repository), crdb_tasks=crdb_tasks_over(self.task_reads)
        )
        self.kept: list[RemovedInstance] = []

    def execute(self) -> None:
        self.step.execute(step_input=STEP_INPUT, keep_result=lambda result: self.kept.append(result))

    def find_outcome(self) -> RemovedInstance | None:
        return self.step.find_outcome(
            step_input=STEP_INPUT,
            kept_result=None,
            keep_result_if_none_kept=lambda result: self.kept.append(result),
        )


def test_a_member_is_removed_by_force(crdb_tasks_over: CrdbTasksOver) -> None:
    harness: Harness = Harness(crdb_tasks_over=crdb_tasks_over, reads=[MEMBER])

    harness.execute()

    harness.repository.start_forced_instance_removal.assert_called_once_with(
        guid="g", instance_id=2, task_id="t"
    )
    assert harness.kept == [REMOVED_NOW]


def test_an_instance_that_already_left_is_not_sent_again(crdb_tasks_over: CrdbTasksOver) -> None:
    harness: Harness = Harness(crdb_tasks_over=crdb_tasks_over, reads=[LEFT])

    harness.execute()

    harness.repository.start_forced_instance_removal.assert_not_called()
    assert harness.kept == [ALREADY_LEFT]


def test_a_failed_task_after_which_the_instance_left_is_a_removal(crdb_tasks_over: CrdbTasksOver) -> None:
    harness: Harness = Harness(crdb_tasks_over=crdb_tasks_over, reads=[MEMBER, LEFT])
    harness.task_reads.wait_until_finished.side_effect = TASK_FAILED

    harness.execute()

    assert harness.kept == [REMOVED_NOW]


def test_a_failed_task_that_left_the_instance_a_member_is_a_failure(crdb_tasks_over: CrdbTasksOver) -> None:
    harness: Harness = Harness(crdb_tasks_over=crdb_tasks_over, reads=[MEMBER, MEMBER])
    harness.task_reads.wait_until_finished.side_effect = TASK_FAILED

    with pytest.raises(CrdbTaskFailedError):
        harness.execute()


@pytest.mark.parametrize(
    argnames=("read", "found"),
    argvalues=[pytest.param(MEMBER, None, id="still-a-member"), pytest.param(LEFT, REMOVED_NOW, id="left")],
)
def test_an_unknown_outcome_is_whether_the_instance_is_still_a_member(
    crdb_tasks_over: CrdbTasksOver, read: Crdb, found: RemovedInstance | None
) -> None:
    assert Harness(crdb_tasks_over=crdb_tasks_over, reads=[read]).find_outcome() == found
