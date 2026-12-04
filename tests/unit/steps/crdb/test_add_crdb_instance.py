from unittest.mock import MagicMock, create_autospec

import pytest
from tests.unit.steps.crdb.conftest import CrdbTasksOver, crdbs_returning

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_tasks import undo_task_id
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.dtos.steps.added_instance import AddedInstance
from redis_enterprise_services.exceptions.cluster import CrdbTaskFailedError
from redis_enterprise_services.steps.crdb.add_crdb_instance import AddCrdbInstanceInput, AddCrdbInstanceStep

COORDINATOR_URL: str = "https://cluster-a.net-a:9443"
MEMBER_URL: str = "https://cluster-c.net-a:9443"
STEP_INPUT: AddCrdbInstanceInput = AddCrdbInstanceInput(
    coordinator=ClusterAddress(network="net-a", api_url=COORDINATOR_URL),
    member=ClusterAddress(network="net-a", api_url=MEMBER_URL),
    guid="g",
    task_id="t",
)


def crdb_with(*, urls: list[str]) -> Crdb:
    return Crdb.model_validate(
        obj={
            "guid": "g",
            "name": "orders",
            "default_db_config": {},
            "instances": [
                {"id": number, "cluster": {"url": url}, "compression": 5 if url == COORDINATOR_URL else 1}
                for number, url in enumerate(urls, start=1)
            ],
        }
    )


def step_over(*, crdb_tasks_over: CrdbTasksOver, urls: list[str]) -> tuple[AddCrdbInstanceStep, MagicMock]:
    repository: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
    repository.read.return_value = crdb_with(urls=urls)
    task_reads: MagicMock = MagicMock()
    task_reads.read_task.return_value = {"status": "finished"}
    task_reads.wait_until_finished.return_value = {"status": "finished"}
    step: AddCrdbInstanceStep = AddCrdbInstanceStep(
        crdbs=crdbs_returning(repository), crdb_tasks=crdb_tasks_over(task_reads)
    )
    return step, repository


def test_the_added_instance_is_the_one_the_crdb_lists_for_the_new_cluster(
    crdb_tasks_over: CrdbTasksOver,
) -> None:
    step, _ = step_over(crdb_tasks_over=crdb_tasks_over, urls=[COORDINATOR_URL, "https://b:9443", MEMBER_URL])
    kept: list[AddedInstance] = []

    step.execute(step_input=STEP_INPUT, keep_result=lambda result: kept.append(result))

    assert kept == [AddedInstance(instance_id=3)]


@pytest.mark.parametrize(
    argnames=("urls", "found"),
    argvalues=[
        pytest.param([COORDINATOR_URL], None, id="not-a-member"),
        pytest.param([COORDINATOR_URL, MEMBER_URL], AddedInstance(instance_id=2), id="member"),
    ],
)
def test_an_unknown_outcome_is_whether_the_new_cluster_is_a_member(
    crdb_tasks_over: CrdbTasksOver, urls: list[str], found: AddedInstance | None
) -> None:
    step, _ = step_over(crdb_tasks_over=crdb_tasks_over, urls=urls)

    assert step.find_outcome(
        step_input=STEP_INPUT, kept_result=None, keep_result_if_none_kept=lambda result: None
    ) == (found)


def test_the_undo_removes_the_added_instance_under_the_undo_task_id(crdb_tasks_over: CrdbTasksOver) -> None:
    step, repository = step_over(crdb_tasks_over=crdb_tasks_over, urls=[COORDINATOR_URL, MEMBER_URL])

    step.compensate(step_input=STEP_INPUT, result=AddedInstance(instance_id=2))

    repository.start_instance_removal.assert_called_once_with(
        guid="g", instance_id=2, task_id=undo_task_id(task_id="t")
    )


def test_the_undo_sends_nothing_when_the_cluster_already_left(crdb_tasks_over: CrdbTasksOver) -> None:
    step, repository = step_over(crdb_tasks_over=crdb_tasks_over, urls=[COORDINATOR_URL])

    step.compensate(step_input=STEP_INPUT, result=AddedInstance(instance_id=2))

    repository.start_instance_removal.assert_not_called()


def test_the_undo_removes_the_instance_the_crdb_lists_now_for_the_new_cluster(
    crdb_tasks_over: CrdbTasksOver,
) -> None:
    step, repository = step_over(
        crdb_tasks_over=crdb_tasks_over, urls=[COORDINATOR_URL, "https://b:9443", MEMBER_URL]
    )

    step.compensate(step_input=STEP_INPUT, result=AddedInstance(instance_id=2))

    assert repository.start_instance_removal.call_args.kwargs["instance_id"] == 3


def test_a_failed_add_that_still_joined_keeps_the_instance_for_the_undo(
    crdb_tasks_over: CrdbTasksOver,
) -> None:
    repository: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
    repository.read.return_value = crdb_with(urls=[COORDINATOR_URL, MEMBER_URL])
    task_reads: MagicMock = MagicMock()
    task_reads.wait_until_finished.side_effect = CrdbTaskFailedError(
        message="failed", cluster_error_code="db_create_failed"
    )
    step: AddCrdbInstanceStep = AddCrdbInstanceStep(
        crdbs=crdbs_returning(repository), crdb_tasks=crdb_tasks_over(task_reads)
    )
    kept: list[AddedInstance] = []

    with pytest.raises(CrdbTaskFailedError):
        step.execute(step_input=STEP_INPUT, keep_result=lambda result: kept.append(result))

    assert kept == [AddedInstance(instance_id=2)]


def test_the_new_site_gets_the_compression_of_the_coordinator(crdb_tasks_over: CrdbTasksOver) -> None:
    step, repository = step_over(crdb_tasks_over=crdb_tasks_over, urls=[COORDINATOR_URL, MEMBER_URL])

    step.execute(step_input=STEP_INPUT, keep_result=lambda result: None)

    assert repository.start_instance_addition.call_args.kwargs["compression"] == 5
