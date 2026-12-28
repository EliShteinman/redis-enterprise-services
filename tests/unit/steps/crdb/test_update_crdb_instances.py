from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import JsonValue
from tests.unit.steps.crdb.conftest import CrdbTasksOver, crdbs_returning

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_tasks import undo_task_id
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.steps.crdb_instances_snapshot import CrdbInstancesSnapshot
from redis_enterprise_services.exceptions.cluster import (
    UnrestorableFieldsError,
    UpdateOutcomeUnclearError,
)
from redis_enterprise_services.models.role_permission import RolePermission
from redis_enterprise_services.steps.crdb.update_crdb_instances import (
    UpdateCrdbInstancesInput,
    UpdateCrdbInstancesStep,
)

NEW_PERMISSIONS: DatabaseFields = DatabaseFields(
    roles_permissions=[RolePermission(role_uid=3, redis_acl_uid=3)]
)
NO_PERMISSIONS: DatabaseFields = DatabaseFields(roles_permissions=[])
STEP_INPUT: UpdateCrdbInstancesInput = UpdateCrdbInstancesInput(
    coordinator=ClusterAddress(network="net-a", api_url="https://cluster-a:9443"),
    guid="g",
    values_by_instance={1: NEW_PERMISSIONS},
    task_id="t",
)
BEFORE: CrdbInstancesSnapshot = CrdbInstancesSnapshot(values_by_instance={1: NO_PERMISSIONS})


def crdb_holding(*, db_config: DatabaseFields) -> Crdb:
    return Crdb.model_validate(
        obj={
            "guid": "g",
            "name": "orders",
            "default_db_config": {},
            "instances": [{"id": 1, "cluster": {"url": "https://cluster-a:9443"}, "db_config": db_config}],
        }
    )


def step_reading(
    *,
    crdb_tasks_over: CrdbTasksOver,
    db_config: DatabaseFields,
    task: JsonValue = None,
) -> tuple[UpdateCrdbInstancesStep, MagicMock, MagicMock]:
    repository: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
    repository.read.return_value = crdb_holding(db_config=db_config)
    task_reads: MagicMock = MagicMock()
    task_reads.read_task.return_value = task if task is not None else {"status": "finished"}
    task_reads.wait_until_finished.return_value = {"status": "finished"}
    step: UpdateCrdbInstancesStep = UpdateCrdbInstancesStep(
        crdbs=crdbs_returning(repository),
        crdb_tasks=crdb_tasks_over(task_reads),
    )
    return step, repository, task_reads


def ignore(result: CrdbInstancesSnapshot) -> None:
    return None


def test_an_instance_without_permissions_is_snapshotted_as_an_empty_list(
    crdb_tasks_over: CrdbTasksOver,
) -> None:
    step, _, _ = step_reading(crdb_tasks_over=crdb_tasks_over, db_config=DatabaseFields())
    kept: list[CrdbInstancesSnapshot] = []

    step.execute(step_input=STEP_INPUT, keep_result=lambda result: kept.append(result))

    assert kept == [BEFORE]


@pytest.mark.parametrize(
    argnames=("db_config", "found"),
    argvalues=[
        pytest.param(NEW_PERMISSIONS, BEFORE, id="applied"),
        pytest.param(DatabaseFields(), None, id="not-applied"),
    ],
)
def test_the_outcome_is_found_by_what_the_instances_hold(
    crdb_tasks_over: CrdbTasksOver,
    db_config: DatabaseFields,
    found: CrdbInstancesSnapshot | None,
) -> None:
    step, _, _ = step_reading(crdb_tasks_over=crdb_tasks_over, db_config=db_config)

    assert (
        step.find_outcome(step_input=STEP_INPUT, kept_result=BEFORE, keep_result_if_none_kept=ignore) == found
    )


def test_instances_holding_something_else_need_manual_intervention(crdb_tasks_over: CrdbTasksOver) -> None:
    step, _, _ = step_reading(
        crdb_tasks_over=crdb_tasks_over,
        db_config=DatabaseFields(roles_permissions=[RolePermission(role_uid=9, redis_acl_uid=9)]),
    )

    with pytest.raises(expected_exception=UpdateOutcomeUnclearError):
        step.find_outcome(step_input=STEP_INPUT, kept_result=BEFORE, keep_result_if_none_kept=ignore)


def test_undoing_puts_the_old_values_back_on_each_instance(crdb_tasks_over: CrdbTasksOver) -> None:
    step, repository, _ = step_reading(
        crdb_tasks_over=crdb_tasks_over,
        db_config=NEW_PERMISSIONS,
    )

    step.compensate(step_input=STEP_INPUT, result=BEFORE)

    assert (
        repository.start_instances_update.call_args.kwargs["values_by_instance"] == BEFORE.values_by_instance
    )


def test_a_patch_whose_task_is_still_running_is_waited_for_before_deciding(
    crdb_tasks_over: CrdbTasksOver,
) -> None:
    step, _, task_reads = step_reading(
        crdb_tasks_over=crdb_tasks_over,
        db_config=NEW_PERMISSIONS,
        task={"status": "started"},
    )

    step.find_outcome(step_input=STEP_INPUT, kept_result=BEFORE, keep_result_if_none_kept=ignore)

    task_reads.wait_until_finished.assert_called_once()


def test_undoing_first_waits_for_both_the_update_and_an_earlier_undo(crdb_tasks_over: CrdbTasksOver) -> None:
    step, _, task_reads = step_reading(
        crdb_tasks_over=crdb_tasks_over,
        db_config=NO_PERMISSIONS,
        task={"status": "started"},
    )

    step.compensate(step_input=STEP_INPUT, result=BEFORE)

    assert [call.kwargs["task_id"] for call in task_reads.wait_until_finished.call_args_list] == [
        "t",
        undo_task_id(task_id="t"),
    ]


def test_a_missing_field_that_is_not_a_list_is_refused_before_the_update(
    crdb_tasks_over: CrdbTasksOver,
) -> None:
    step, _, _ = step_reading(crdb_tasks_over=crdb_tasks_over, db_config=DatabaseFields())
    unset_scalar: UpdateCrdbInstancesInput = STEP_INPUT.model_copy(
        update={"values_by_instance": {1: DatabaseFields(proxy_policy="single")}}
    )

    with pytest.raises(expected_exception=UnrestorableFieldsError):
        step.execute(step_input=unset_scalar, keep_result=ignore)
