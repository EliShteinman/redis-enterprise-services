import logging
from typing import Any

from redis_enterprise_services.commands.command_kind import CommandKind
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.enums.errors import operation_error_code
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.enums.saga import SagaStatus
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.operations.errors.public_errors import public_error
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepRecord

logger: logging.Logger = logging.getLogger(name=__name__)

OPERATION_STATUS_BY_FAILED_SAGA_STATUS: dict[SagaStatus, OperationStatus] = {
    SagaStatus.ROLLED_BACK: OperationStatus.ROLLED_BACK,
    SagaStatus.REQUIRES_MANUAL_INTERVENTION: OperationStatus.REQUIRES_MANUAL_INTERVENTION,
}


class OutcomeTranslator[TPrepared]:
    def __init__(self, *, kind: CommandKind[Any, TPrepared], errors: ErrorSettings) -> None:
        self._kind: CommandKind[Any, TPrepared] = kind
        self._errors: ErrorSettings = errors

    def operation_from_ended_record(
        self,
        *,
        trace_id: str,
        prepared: TPrepared,
        record: SagaRecord,
        interruption_error: PublicError,
    ) -> Operation:
        if record.status is SagaStatus.SUCCEEDED:
            return self._kind.succeeded_operation(trace_id=trace_id, prepared=prepared, record=record)
        return Operation.failed(
            trace_id=trace_id,
            status=OPERATION_STATUS_BY_FAILED_SAGA_STATUS[record.status],
            error=self._stopped_step_error(
                prepared=prepared, record=record, interruption_error=interruption_error
            ),
            not_rolled_back=self.remaining_resources(prepared=prepared, record=record),
            database=self._kind.database_after_failure(prepared=prepared, record=record),
        )

    def remaining_resources(self, *, prepared: TPrepared, record: SagaRecord) -> list[RemainingResource]:
        return self._kind.remaining_resources(prepared=prepared, record=record, errors=self._errors)

    def _stopped_step_error(
        self, *, prepared: TPrepared, record: SagaRecord, interruption_error: PublicError
    ) -> PublicError:
        stopped_step: StepRecord | None = record.stopped_step()
        if stopped_step is None or stopped_step.error is None:
            logger.warning(
                msg=f"saga {record.saga_id} ended {record.status.value} and its stopped step has no error "
                f"(it was interrupted), reported as {interruption_error.code}"
            )
            return interruption_error
        return public_error(
            errors=self._errors,
            code=operation_error_code(self._errors.public_code_of(internal_code=stopped_step.error.code)),
            message=stopped_step.error.message,
            cluster_url=self._kind.cluster_of_step(prepared=prepared, step_key=stopped_step.key).api_url,
            cluster_error_code=stopped_step.error.remote_code,
        )
