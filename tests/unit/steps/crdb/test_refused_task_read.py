from typing import Any
from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import BaseModel
from tests.unit.cluster.waiting.test_crdb_tasks import connection_failing_with, tasks
from tests.unit.saga.test_saga_executor import (
    SETTINGS,
    InMemorySagaLock,
    InMemorySagaRecordWriter,
    RecordingSleeper,
)
from tests.unit.steps.crdb.conftest import crdbs_returning, opened_clusters
from tests.unit.steps.crdb.test_create_crdb import STEP_INPUT

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.waiting.crdb_tasks import CrdbTasks
from redis_enterprise_services.composition.resource_kinds import ResourceKinds
from redis_enterprise_services.crdbs.crdb_deleter import CrdbDeleter
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.enums.saga import SagaStatus
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.engine.compensator import Compensator
from redis_enterprise_services.saga.engine.saga_executor import SagaExecutor
from redis_enterprise_services.saga.engine.step_runner import StepRunner
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.steps.crdb.create_crdb import CreateCrdbStep
from redis_enterprise_services.steps.crdb.delete_crdb import DeleteCrdbInput, DeleteCrdbStep
from redis_enterprise_services.steps.crdb.local_database import LocalDatabase
from redis_enterprise_services.steps.failure_classifier import ClusterFailureClassifier

type AnyStep = SagaStep[Any, Any]


def run_creation_with_refused_task_read(
    *, status: int, error_code: str | None, lock: InMemorySagaLock
) -> SagaRecord:
    repository: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
    repository.list_crdb_names.return_value = []
    clusters: MagicMock = opened_clusters()
    clusters.open.return_value.connection = connection_failing_with(
        error=ClusterRejectedRequestError(
            message="m", cluster_status_code=status, cluster_error_code=error_code
        )
    )
    crdbs: MagicMock = crdbs_returning(repository)
    crdb_tasks: CrdbTasks = tasks()
    step: CreateCrdbStep = CreateCrdbStep(
        crdbs=crdbs,
        crdb_tasks=crdb_tasks,
        crdb_deleter=CrdbDeleter(crdbs=crdbs, crdb_tasks=crdb_tasks),
        clusters=clusters,
    )
    return run_saga(step=step, step_input=STEP_INPUT, lock=lock)


def run_saga(*, step: AnyStep, step_input: BaseModel, lock: InMemorySagaLock) -> SagaRecord:
    classifier: ClusterFailureClassifier = ClusterFailureClassifier()
    sleeper: RecordingSleeper = RecordingSleeper()
    return SagaExecutor(
        record_writer=InMemorySagaRecordWriter(),
        lock=lock,
        runner=StepRunner(settings=SETTINGS, classifier=classifier, sleep=sleeper),
        compensator=Compensator(settings=SETTINGS, classifier=classifier, sleep=sleeper),
    ).run(
        saga_id="trace-1",
        plan=SagaPlan(
            steps=[PlannedStep(key="crdb", step=step, build_input=lambda step_results: step_input)],
            lock_keys=["cluster-a/orders"],
        ),
        check_before_start=lambda: None,
    )


@pytest.mark.parametrize(
    argnames=("status", "error_code"), argvalues=[(401, None), (403, "forbidden"), (404, "not_found")]
)
def test_a_creation_whose_task_read_is_refused_stops_for_manual_intervention(
    status: int, error_code: str | None
) -> None:
    record: SagaRecord = run_creation_with_refused_task_read(
        status=status, error_code=error_code, lock=InMemorySagaLock()
    )

    assert record.status is SagaStatus.REQUIRES_MANUAL_INTERVENTION


def test_a_creation_whose_task_read_is_refused_keeps_the_lock() -> None:
    lock: InMemorySagaLock = InMemorySagaLock()

    run_creation_with_refused_task_read(status=403, error_code="forbidden", lock=lock)

    assert lock.held_by == "trace-1"


def test_a_crdb_delete_whose_task_read_is_refused_does_not_end_rolled_back() -> None:
    coordinator: ClusterAddress = STEP_INPUT.coordinator
    clusters: MagicMock = opened_clusters()
    clusters.open.return_value.connection = connection_failing_with(
        error=ClusterRejectedRequestError(
            message="m", cluster_status_code=403, cluster_error_code="forbidden"
        )
    )
    crdbs: MagicMock = crdbs_returning(create_autospec(spec=RestCrdbRepository, instance=True))
    step: DeleteCrdbStep = DeleteCrdbStep(
        crdb_deleter=CrdbDeleter(crdbs=crdbs, crdb_tasks=tasks()),
        databases=ResourceKinds(default_tags=[]).database,
        clusters=clusters,
    )
    delete_input: DeleteCrdbInput = DeleteCrdbInput(
        coordinator=coordinator,
        guid="d71cefce-4e31-41fd-b654-37cbb2f39a01",
        name="orders",
        task_id="t1",
        local_databases=[LocalDatabase(cluster=coordinator, db_uid=3)],
    )

    record: SagaRecord = run_saga(step=step, step_input=delete_input, lock=InMemorySagaLock())

    assert record.status is SagaStatus.REQUIRES_MANUAL_INTERVENTION
