import logging
from functools import partial

from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.creation.creation_outcome_translator import CreationOutcomeTranslator
from redis_enterprise_services.creation.preparation.creation_preparation import PreparedCreation
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.operations.errors.public_errors import (
    internal_error,
    rejection_error_of,
    unexpected_error,
)
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.operation_store import OperationStore
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.planning.name_availability import NameAvailability, requested_names
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.single_site_creation_planner import SingleSiteCreationPlanner
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.engine.saga_executor import SagaExecutor

logger: logging.Logger = logging.getLogger(name=__name__)


class CreationExecution:
    def __init__(
        self,
        *,
        name_availability: NameAvailability,
        resource_naming: UserResourceNaming,
        planner: SingleSiteCreationPlanner,
        saga_executor: SagaExecutor,
        outcome_translator: CreationOutcomeTranslator,
        operation_store: OperationStore,
        errors: ErrorSettings,
    ) -> None:
        self._name_availability: NameAvailability = name_availability
        self._resource_naming: UserResourceNaming = resource_naming
        self._planner: SingleSiteCreationPlanner = planner
        self._saga_executor: SagaExecutor = saga_executor
        self._outcome_translator: CreationOutcomeTranslator = outcome_translator
        self._operation_store: OperationStore = operation_store
        self._errors: ErrorSettings = errors

    def run_and_save(self, *, trace_id: str, prepared_creation: PreparedCreation) -> Operation:
        operation: Operation = self._run_saga_and_translate_outcome(
            trace_id=trace_id, prepared_creation=prepared_creation
        )
        self._operation_store.save(operation=operation)
        return operation

    def _run_saga_and_translate_outcome(
        self, *, trace_id: str, prepared_creation: PreparedCreation
    ) -> Operation:
        try:
            record: SagaRecord = self._saga_executor.run(
                saga_id=trace_id,
                plan=self._planner.plan(cluster=prepared_creation.cluster, spec=prepared_creation.spec),
                check_before_start=partial(self._ensure_names_free, prepared_creation=prepared_creation),
            )
        except RedisEnterpriseServicesError as error:
            return rejected_operation(
                trace_id=trace_id,
                error=rejection_error_of(
                    errors=self._errors, error=error, fallback_cluster_url=prepared_creation.cluster.api_url
                ),
            )
        except Exception as error:
            logger.critical(msg=f"creation {trace_id} did not start on an unexpected error", exc_info=True)
            return rejected_operation(
                trace_id=trace_id, error=unexpected_error(errors=self._errors, error=error)
            )
        return self._translated_or_manual_intervention_operation(
            trace_id=trace_id, prepared_creation=prepared_creation, record=record
        )

    def _ensure_names_free(self, *, prepared_creation: PreparedCreation) -> None:
        self._name_availability.ensure_free(
            clusters=[prepared_creation.cluster],
            requested_names=requested_names(
                spec=prepared_creation.spec, resource_naming=self._resource_naming
            ),
        )

    def _translated_or_manual_intervention_operation(
        self, *, trace_id: str, prepared_creation: PreparedCreation, record: SagaRecord
    ) -> Operation:
        try:
            return self._outcome_translator.operation_from_ended_record(
                trace_id=trace_id,
                prepared_creation=prepared_creation,
                record=record,
                interruption_error=internal_error(errors=self._errors),
            )
        except Exception as error:
            logger.critical(
                msg=f"saga {trace_id} ended {record.status.value}, but its result cannot be read",
                exc_info=True,
            )
            return Operation.failed(
                trace_id=trace_id,
                status=OperationStatus.REQUIRES_MANUAL_INTERVENTION,
                error=unexpected_error(errors=self._errors, error=error),
                not_rolled_back=self._remaining_resources_if_readable(
                    trace_id=trace_id, prepared_creation=prepared_creation, record=record
                ),
            )

    def _remaining_resources_if_readable(
        self, *, trace_id: str, prepared_creation: PreparedCreation, record: SagaRecord
    ) -> list[RemainingResource] | None:
        try:
            return self._outcome_translator.remaining_resources(
                prepared_creation=prepared_creation, record=record
            )
        except Exception:
            logger.critical(
                msg=f"what saga {trace_id} left on the cluster cannot be read either", exc_info=True
            )
            return None


def rejected_operation(*, trace_id: str, error: PublicError) -> Operation:
    logger.warning(msg=f"operation {trace_id} is rejected: {error.code}: {error.message}")
    return Operation.rejected(trace_id=trace_id, error=error)
