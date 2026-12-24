import logging

from redis_enterprise_services.enums.operation import FinalizeAbandonedResult, OperationStatus
from redis_enterprise_services.enums.saga import SagaStatus
from redis_enterprise_services.operations.errors.public_errors import internal_error
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.recovery.abandoned_candidates import AbandonedCandidates
from redis_enterprise_services.recovery.abandoned_finalization import AbandonedFinalization
from redis_enterprise_services.recovery.abandoned_finalizer import AbandonedFinalizer
from redis_enterprise_services.recovery.stored_saga import StoredSaga
from redis_enterprise_services.recovery.stored_saga_reader import StoredSagaReader
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.telemetry.service_metrics import count_abandoned_operation

logger: logging.Logger = logging.getLogger(name=__name__)


class AbandonedSweep:
    def __init__(
        self, *, candidates: AbandonedCandidates, saga_reader: StoredSagaReader, finalizer: AbandonedFinalizer
    ) -> None:
        self._candidates: AbandonedCandidates = candidates
        self._saga_reader: StoredSagaReader = saga_reader
        self._finalizer: AbandonedFinalizer = finalizer

    def sweep(self) -> None:
        trace_ids: list[str] = self._candidates.trace_ids()
        logger.debug(msg=f"checking {len(trace_ids)} running operations without a heartbeat")
        for trace_id in trace_ids:
            self._finalize_abandoned(trace_id=trace_id)

    def _finalize_abandoned(self, *, trace_id: str) -> None:
        finalization: AbandonedFinalization = finalization_after_crash(
            trace_id=trace_id, saga=self._saga_reader.find(trace_id=trace_id)
        )
        result: FinalizeAbandonedResult = self._finalizer.finalize_if_still_abandoned(
            finalization=finalization
        )
        log_finalize_result(trace_id=trace_id, status=finalization.operation.status, result=result)
        if result is FinalizeAbandonedResult.FINALIZED:
            count_abandoned_operation(status=finalization.operation.status)


def finalization_after_crash(*, trace_id: str, saga: StoredSaga | None) -> AbandonedFinalization:
    return AbandonedFinalization(
        operation=operation_after_crash(trace_id=trace_id, saga=saga),
        expected_saga=saga,
        interrupted_saga=interrupted_running_saga(saga=saga),
        releases_locks=locks_are_free_after_crash(saga=saga),
    )


def operation_after_crash(*, trace_id: str, saga: StoredSaga | None) -> Operation:
    status: OperationStatus = status_after_crash(saga=saga)
    return Operation.failed(
        trace_id=trace_id,
        status=status,
        error=internal_error(),
        not_rolled_back=[] if status is OperationStatus.ROLLED_BACK else None,
    )


def status_after_crash(*, saga: StoredSaga | None) -> OperationStatus:
    match saga:
        case None:
            return OperationStatus.REJECTED
        case StoredSaga(record=SagaRecord(status=SagaStatus.ROLLED_BACK)):
            return OperationStatus.ROLLED_BACK
        case _:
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
    match result:
        case FinalizeAbandonedResult.FINALIZED:
            logger.critical(
                msg=f"operation {trace_id} was left by a pod that stopped, finalized as {status.value}"
            )
        case FinalizeAbandonedResult.SAGA_CHANGED:
            logger.warning(msg=f"saga {trace_id} changed while it was checked, it is checked again next time")
        case FinalizeAbandonedResult.NO_OPERATION_RECORD:
            logger.warning(
                msg=f"open operation {trace_id} has no operation record, it left the open operations"
            )
        case FinalizeAbandonedResult.NOT_ABANDONED:
            pass
