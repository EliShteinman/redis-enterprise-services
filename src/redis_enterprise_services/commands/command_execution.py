import logging
from functools import partial
from typing import Any

from redis_enterprise_services.commands.command_kind import CommandKind
from redis_enterprise_services.commands.outcome_translator import OutcomeTranslator
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.operations.errors.public_errors import (
    rejection_error_of,
    unexpected_error,
)
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.operation_store import OperationStore
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.engine.saga_executor import SagaExecutor
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan

logger: logging.Logger = logging.getLogger(name=__name__)


class CommandExecution[TPrepared]:
    def __init__(
        self,
        *,
        kind: CommandKind[Any, TPrepared],
        saga_executor: SagaExecutor,
        outcome_translator: OutcomeTranslator[TPrepared],
        operation_store: OperationStore,
    ) -> None:
        self._kind: CommandKind[Any, TPrepared] = kind
        self._saga_executor: SagaExecutor = saga_executor
        self._outcome_translator: OutcomeTranslator[TPrepared] = outcome_translator
        self._operation_store: OperationStore = operation_store

    def run_and_save(self, *, trace_id: str, prepared: TPrepared) -> Operation:
        operation: Operation = self._run_saga_and_translate_outcome(trace_id=trace_id, prepared=prepared)
        self._operation_store.save(operation=operation)
        return operation

    def _run_saga_and_translate_outcome(self, *, trace_id: str, prepared: TPrepared) -> Operation:
        try:
            record: SagaRecord = self._run_saga(trace_id=trace_id, prepared=prepared)
        except RedisEnterpriseServicesError as error:
            fallback_cluster_url: str = self._kind.fallback_cluster_url(prepared=prepared)
            return rejected_operation(
                trace_id=trace_id,
                error=rejection_error_of(error=error, fallback_cluster_url=fallback_cluster_url),
            )
        except Exception as error:
            logger.critical(msg=f"operation {trace_id} did not start on an unexpected error", exc_info=True)
            return rejected_operation(trace_id=trace_id, error=unexpected_error(error=error))
        return self._translated_or_manual_intervention_operation(
            trace_id=trace_id, prepared=prepared, record=record
        )

    def _run_saga(self, *, trace_id: str, prepared: TPrepared) -> SagaRecord:
        plan: SagaPlan = self._kind.plan(trace_id=trace_id, prepared=prepared)
        return self._saga_executor.run(
            saga_id=trace_id,
            plan=plan,
            check_before_start=partial(self._kind.check_before_start, prepared=prepared),
        )

    def _translated_or_manual_intervention_operation(
        self, *, trace_id: str, prepared: TPrepared, record: SagaRecord
    ) -> Operation:
        try:
            return self._outcome_translator.operation_from_ended_record(
                trace_id=trace_id, prepared=prepared, record=record
            )
        except Exception as error:
            logger.critical(
                msg=f"saga {trace_id} ended {record.status.value}, but its result cannot be read",
                exc_info=True,
            )
            return self._unreadable_result_operation(
                trace_id=trace_id, prepared=prepared, record=record, error=error
            )

    def _unreadable_result_operation(
        self, *, trace_id: str, prepared: TPrepared, record: SagaRecord, error: Exception
    ) -> Operation:
        return Operation.failed(
            trace_id=trace_id,
            status=OperationStatus.REQUIRES_MANUAL_INTERVENTION,
            error=unexpected_error(error=error),
            not_rolled_back=self._remaining_resources_if_readable(
                trace_id=trace_id, prepared=prepared, record=record
            ),
        )

    def _remaining_resources_if_readable(
        self, *, trace_id: str, prepared: TPrepared, record: SagaRecord
    ) -> list[RemainingResource] | None:
        try:
            return self._outcome_translator.remaining_resources(prepared=prepared, record=record)
        except Exception:
            logger.critical(
                msg=f"what saga {trace_id} left on the cluster cannot be read either", exc_info=True
            )
            return None


def rejected_operation(*, trace_id: str, error: PublicError) -> Operation:
    logger.warning(msg=f"operation {trace_id} is rejected: {error.code}: {error.message}")
    return Operation.rejected(trace_id=trace_id, error=error)
