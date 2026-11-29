import logging
from typing import Any

from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.creation.creation_kind import CreationKind
from redis_enterprise_services.creation.creation_result import created_crdb_guid_or_none, created_uid_or_none
from redis_enterprise_services.enums.errors import operation_error_code
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.enums.saga import SagaStatus
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.operations.errors.public_errors import public_error
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveDatabaseResult,
)
from redis_enterprise_services.operations.results.database_result import DatabaseResult
from redis_enterprise_services.planning.planned import PlannedResource
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepError, StepRecord

logger: logging.Logger = logging.getLogger(name=__name__)

OPERATION_STATUS_BY_FAILED_SAGA_STATUS: dict[SagaStatus, OperationStatus] = {
    SagaStatus.ROLLED_BACK: OperationStatus.ROLLED_BACK,
    SagaStatus.REQUIRES_MANUAL_INTERVENTION: OperationStatus.REQUIRES_MANUAL_INTERVENTION,
}


class CreationOutcomeTranslator[TPrepared]:
    def __init__(self, *, kind: CreationKind[Any, TPrepared], errors: ErrorSettings) -> None:
        self._kind: CreationKind[Any, TPrepared] = kind
        self._errors: ErrorSettings = errors

    def operation_from_ended_record(
        self,
        *,
        trace_id: str,
        prepared_creation: TPrepared,
        record: SagaRecord,
        interruption_error: PublicError,
    ) -> Operation:
        if record.status is SagaStatus.SUCCEEDED:
            return succeeded_operation(
                trace_id=trace_id,
                database=self._kind.database_result(prepared_creation=prepared_creation, record=record),
            )
        return Operation.failed(
            trace_id=trace_id,
            status=OPERATION_STATUS_BY_FAILED_SAGA_STATUS[record.status],
            error=self._stopped_step_error(
                prepared_creation=prepared_creation, record=record, interruption_error=interruption_error
            ),
            not_rolled_back=self.remaining_resources(prepared_creation=prepared_creation, record=record),
        )

    def remaining_resources(
        self, *, prepared_creation: TPrepared, record: SagaRecord
    ) -> list[RemainingResource]:
        planned_by_step_key: dict[str, PlannedResource] = self._kind.planned_resources(
            prepared_creation=prepared_creation
        )
        return [
            remaining_resource(
                errors=self._errors, planned=planned_by_step_key[step.key], record=record, step=step
            )
            for step in record.not_rolled_back_steps()
            if step.key in planned_by_step_key
        ]

    def _stopped_step_error(
        self, *, prepared_creation: TPrepared, record: SagaRecord, interruption_error: PublicError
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
            cluster_url=self._kind.cluster_of_step(
                prepared_creation=prepared_creation, step_key=stopped_step.key
            ).api_url,
            cluster_error_code=stopped_step.error.remote_code,
        )


def remaining_resource(
    *, errors: ErrorSettings, planned: PlannedResource, record: SagaRecord, step: StepRecord
) -> RemainingResource:
    return RemainingResource(
        cluster_url=planned.cluster.api_url,
        resource_type=planned.resource_type,
        name=planned.name,
        uid=created_uid_or_none(record=record, step_key=planned.uid_step_key),
        crdb_guid=created_crdb_guid_or_none(record=record, planned=planned),
        last_error=public_code_and_message(errors=errors, error=step.last_error()),
    )


def public_code_and_message(*, errors: ErrorSettings, error: StepError | None) -> str | None:
    if error is None:
        return None
    return f"{errors.public_code_of(internal_code=error.code)}: {error.message}"


def succeeded_operation(*, trace_id: str, database: DatabaseResult | ActiveActiveDatabaseResult) -> Operation:
    return Operation(trace_id=trace_id, status=OperationStatus.SUCCEEDED, database=database)
