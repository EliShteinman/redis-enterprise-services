import logging

from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.enums.operation import FinalizeAbandonedResult, OperationStatus
from redis_enterprise_services.enums.saga import SagaStatus
from redis_enterprise_services.operations.errors.public_errors import internal_error
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.recovery.abandoned_store import AbandonedStore, StoredSaga
from redis_enterprise_services.saga.contract.saga_record import SagaRecord

logger: logging.Logger = logging.getLogger(name=__name__)


class AbandonedSweep:
    def __init__(self, *, store: AbandonedStore, errors: ErrorSettings) -> None:
        self._store: AbandonedStore = store
        self._errors: ErrorSettings = errors

    def sweep(self) -> None:
        trace_ids: list[str] = self._store.abandoned_candidate_trace_ids()
        logger.debug(msg=f"checking {len(trace_ids)} running operations without a heartbeat")
        for trace_id in trace_ids:
            self._finalize_abandoned(trace_id=trace_id)

    def _finalize_abandoned(self, *, trace_id: str) -> None:
        saga: StoredSaga | None = self._store.find_saga(trace_id=trace_id)
        operation: Operation = operation_after_crash(trace_id=trace_id, saga=saga, errors=self._errors)
        result: FinalizeAbandonedResult = self._store.finalize_if_still_abandoned(
            operation=operation,
            expected_saga=saga,
            interrupted_saga=interrupted_running_saga(saga=saga),
            release_locks=locks_are_free_after_crash(saga=saga),
        )
        log_finalize_result(trace_id=trace_id, status=operation.status, result=result)


def operation_after_crash(*, trace_id: str, saga: StoredSaga | None, errors: ErrorSettings) -> Operation:
    status: OperationStatus = status_after_crash(saga=saga)
    return Operation.failed(
        trace_id=trace_id,
        status=status,
        error=internal_error(errors=errors),
        not_rolled_back=[] if status is OperationStatus.ROLLED_BACK else None,
    )


def status_after_crash(*, saga: StoredSaga | None) -> OperationStatus:
    if saga is None:
        return OperationStatus.REJECTED
    if saga.record is not None and saga.record.status is SagaStatus.ROLLED_BACK:
        return OperationStatus.ROLLED_BACK
    return OperationStatus.REQUIRES_MANUAL_INTERVENTION


def interrupted_running_saga(*, saga: StoredSaga | None) -> SagaRecord | None:
    if saga is None or saga.record is None or saga.record.status is not SagaStatus.RUNNING:
        return None
    return saga.record.interrupted_copy()


def locks_are_free_after_crash(*, saga: StoredSaga | None) -> bool:
    if saga is None:
        return True
    return saga.record is not None and saga.record.has_ended_cleanly()


def log_finalize_result(*, trace_id: str, status: OperationStatus, result: FinalizeAbandonedResult) -> None:
    if result is FinalizeAbandonedResult.FINALIZED:
        logger.critical(
            msg=f"operation {trace_id} was left by a pod that stopped, finalized as {status.value}"
        )
    elif result is FinalizeAbandonedResult.SAGA_CHANGED:
        logger.warning(msg=f"saga {trace_id} changed while it was checked, it is checked again next time")
