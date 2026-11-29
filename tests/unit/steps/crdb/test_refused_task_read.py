from typing import Any
from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import BaseModel, SecretStr
from tests.unit.cluster.waiting.test_crdb_tasks import waiter_failing_with
from tests.unit.saga.test_saga_executor import (
    SETTINGS,
    InMemorySagaLock,
    InMemorySagaRecordWriter,
    RecordingSleeper,
)
from tests.unit.steps.crdb.test_create_crdb import STEP_INPUT

from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.waiting.crdb_tasks import CrdbTasks
from redis_enterprise_services.config.service_config import ServiceConfig
from redis_enterprise_services.configured_cluster import ClusterCredentials
from redis_enterprise_services.crdbs.crdb_deletion import CrdbDeletion
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.enums.saga import SagaStatus
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.engine.compensator import Compensator
from redis_enterprise_services.saga.engine.saga_executor import SagaExecutor
from redis_enterprise_services.saga.engine.step_runner import StepRunner
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.steps.crdb.create_crdb import CreateCrdbStep
from redis_enterprise_services.steps.crdb.delete_crdb import DeleteCrdbInput, DeleteCrdbStep, LocalDatabase
from redis_enterprise_services.steps.failure_classifier import ClusterFailureClassifier

type AnyStep = SagaStep[Any, Any]


def run_creation_with_refused_task_read(
    *, status: int, error_code: str | None, config: ServiceConfig, lock: InMemorySagaLock
) -> SagaRecord:
    repository: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
    repository.list_crdb_names.return_value = []
    crdb_tasks: CrdbTasks = waiter_failing_with(
        error=ClusterRejectedRequestError(
            message="m", cluster_status_code=status, cluster_error_code=error_code
        ),
        settings=config,
    )
    step: CreateCrdbStep = CreateCrdbStep(
        repository=repository,
        crdb_tasks=crdb_tasks,
        crdb_deletion=CrdbDeletion(repository=repository, crdb_tasks=crdb_tasks),
        target_resolver=ClusterTargetResolver(
            credentials_by_api_url={
                member.api_url: ClusterCredentials(username="admin", password=SecretStr("secret"))
                for member in STEP_INPUT.members
            },
        ),
        settings=config.crdb.task,
    )
    return run_saga(step=step, step_input=STEP_INPUT, config=config, lock=lock)


def run_saga(
    *, step: AnyStep, step_input: BaseModel, config: ServiceConfig, lock: InMemorySagaLock
) -> SagaRecord:
    classifier: ClusterFailureClassifier = ClusterFailureClassifier(cluster_api=config.cluster_api)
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
    status: int, error_code: str | None, service_config: ServiceConfig
) -> None:
    record: SagaRecord = run_creation_with_refused_task_read(
        status=status, error_code=error_code, config=service_config, lock=InMemorySagaLock()
    )

    assert record.status is SagaStatus.REQUIRES_MANUAL_INTERVENTION


def test_a_creation_whose_task_read_is_refused_keeps_the_lock(service_config: ServiceConfig) -> None:
    lock: InMemorySagaLock = InMemorySagaLock()

    run_creation_with_refused_task_read(status=403, error_code="forbidden", config=service_config, lock=lock)

    assert lock.held_by == "trace-1"


def test_a_crdb_delete_whose_task_read_is_refused_does_not_end_rolled_back(
    service_config: ServiceConfig,
) -> None:
    crdb_tasks: CrdbTasks = waiter_failing_with(
        error=ClusterRejectedRequestError(
            message="m", cluster_status_code=403, cluster_error_code="forbidden"
        ),
        settings=service_config,
    )
    crdbs: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
    coordinator: ClusterAddress = STEP_INPUT.coordinator
    step: DeleteCrdbStep = DeleteCrdbStep(
        crdb_deletion=CrdbDeletion(repository=crdbs, crdb_tasks=crdb_tasks),
        databases=create_autospec(spec=RestResourceRepository, instance=True),
        target_resolver=ClusterTargetResolver(
            credentials_by_api_url={
                coordinator.api_url: ClusterCredentials(username="admin", password=SecretStr("secret"))
            },
        ),
    )
    delete_input: DeleteCrdbInput = DeleteCrdbInput(
        coordinator=coordinator,
        guid="d71cefce-4e31-41fd-b654-37cbb2f39a01",
        name="orders",
        task_id="t1",
        local_databases=[LocalDatabase(cluster=coordinator, db_uid=3)],
    )

    record: SagaRecord = run_saga(
        step=step, step_input=delete_input, config=service_config, lock=InMemorySagaLock()
    )

    assert record.status is SagaStatus.REQUIRES_MANUAL_INTERVENTION
