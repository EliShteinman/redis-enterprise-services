import logging
from collections.abc import Callable
from functools import partial

from redis_enterprise_services.background.thread_pool_task_runner import ThreadPoolTaskRunner
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.liveness.in_process_operation_heartbeats import InProcessOperationHeartbeats
from redis_enterprise_services.operations.errors.public_errors import internal_error
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.operation_store import OperationStore
from redis_enterprise_services.operations.prepared_run import PreparedRun

logger: logging.Logger = logging.getLogger(name=__name__)


class OperationStarter:
    def __init__(
        self,
        *,
        store: OperationStore,
        task_runner: ThreadPoolTaskRunner,
        operation_heartbeats: InProcessOperationHeartbeats,
        errors: ErrorSettings,
    ) -> None:
        self._store: OperationStore = store
        self._task_runner: ThreadPoolTaskRunner = task_runner
        self._operation_heartbeats: InProcessOperationHeartbeats = operation_heartbeats
        self._errors: ErrorSettings = errors

    def start_once(self, *, trace_id: str, prepare_run: Callable[[], PreparedRun]) -> None:
        existing: Operation | None = self._store.find(trace_id=trace_id)
        if existing is not None:
            log_existing_operation(operation=existing)
            return
        self._start_if_absent(trace_id=trace_id, prepared_run=prepare_run())

    def _start_if_absent(self, *, trace_id: str, prepared_run: PreparedRun) -> None:
        existing: Operation | None = self._store.create_if_absent(operation=Operation(trace_id=trace_id))
        if existing is not None:
            log_existing_operation(operation=existing)
            return
        self._run_in_background(trace_id=trace_id, prepared_run=prepared_run)
        logger.info(msg=f"{prepared_run.task_name} is started as {trace_id}")

    def _run_in_background(self, *, trace_id: str, prepared_run: PreparedRun) -> None:
        self._operation_heartbeats.track(trace_id=trace_id)
        try:
            self._task_runner.submit(
                task_name=prepared_run.task_name,
                task=self._operation_heartbeats.stopping_heartbeat_when_done(
                    trace_id=trace_id, task=prepared_run.task
                ),
                on_cancelled=partial(
                    self._reject_cancelled, trace_id=trace_id, task_name=prepared_run.task_name
                ),
            )
        except RuntimeError as submit_error:
            logger.critical(msg=f"{prepared_run.task_name} cannot run in the background: {submit_error!r}")
            self._reject_never_run(trace_id=trace_id)
            raise

    def _reject_cancelled(self, *, trace_id: str, task_name: str) -> None:
        logger.warning(msg=f"{task_name} never ran, the service is shutting down: {trace_id} is rejected")
        self._reject_never_run(trace_id=trace_id)

    def _reject_never_run(self, *, trace_id: str) -> None:
        self._store.save(
            operation=Operation.rejected(trace_id=trace_id, error=internal_error(errors=self._errors))
        )
        self._operation_heartbeats.stop_heartbeat(trace_id=trace_id)


def log_existing_operation(*, operation: Operation) -> None:
    logger.info(msg=f"operation {operation.trace_id} already exists, it is {operation.status.value}")
