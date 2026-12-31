import logging

from redis_enterprise_services.creation.creation_result import created_database_result, created_uid_or_none
from redis_enterprise_services.creation.preparation.creation_preparation import PreparedCreation
from redis_enterprise_services.enums.errors import operation_error_code
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.enums.saga import SagaStatus
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.operations.errors.public_errors import (
    internal_error,
    public_code_of,
    public_error,
)
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.database_result import DatabaseResult
from redis_enterprise_services.planning.planned import (
    PlannedResource,
    UserResourceNaming,
    planned_single_site_creation,
)
from redis_enterprise_services.planning.site import Site
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepError, StepRecord

logger: logging.Logger = logging.getLogger(name=__name__)

OPERATION_STATUS_BY_FAILED_SAGA_STATUS: dict[SagaStatus, OperationStatus] = {
    SagaStatus.ROLLED_BACK: OperationStatus.ROLLED_BACK,
    SagaStatus.REQUIRES_MANUAL_INTERVENTION: OperationStatus.REQUIRES_MANUAL_INTERVENTION,
}


class CreationOutcomeTranslator:
    def __init__(self, *, resource_naming: UserResourceNaming) -> None:
        self._resource_naming: UserResourceNaming = resource_naming

    def operation_from_ended_record(
        self, *, trace_id: str, prepared_creation: PreparedCreation, record: SagaRecord
    ) -> Operation:
        if record.status is SagaStatus.SUCCEEDED:
            return succeeded_operation(
                trace_id=trace_id,
                database=created_database_result(
                    cluster=prepared_creation.cluster,
                    spec=prepared_creation.spec,
                    record=record,
                    resource_naming=self._resource_naming,
                ),
            )
        return Operation.failed(
            trace_id=trace_id,
            status=OPERATION_STATUS_BY_FAILED_SAGA_STATUS[record.status],
            error=stopped_step_error(cluster=prepared_creation.cluster, record=record),
            not_rolled_back=self.remaining_resources(prepared_creation=prepared_creation, record=record),
        )

    def remaining_resources(
        self, *, prepared_creation: PreparedCreation, record: SagaRecord
    ) -> list[RemainingResource]:
        return remaining_of(
            planned=planned_single_site_creation(
                spec=prepared_creation.spec,
                resource_naming=self._resource_naming,
                site=Site.alone(cluster=prepared_creation.cluster),
            ),
            record=record,
        )


def remaining_of(*, planned: list[PlannedResource], record: SagaRecord) -> list[RemainingResource]:
    return [
        remaining_resource(planned=resource, record=record, step=step)
        for step in record.not_rolled_back_steps()
        for resource in planned
        if resource.step_key == step.key
    ]


def stopped_step_error(*, cluster: ConfiguredCluster, record: SagaRecord) -> PublicError:
    stopped_step: StepRecord | None = record.stopped_step()
    if not stopped_step or not stopped_step.error:
        interruption_error: PublicError = internal_error()
        logger.warning(
            msg=f"saga {record.saga_id} ended {record.status.value} and its stopped step has no error "
            f"(it was interrupted), reported as {interruption_error.code}"
        )
        return interruption_error
    return public_error(
        code=operation_error_code(public_code_of(internal_code=stopped_step.error.code)),
        message=stopped_step.error.message,
        cluster_url=cluster.api_url,
        cluster_error_code=stopped_step.error.remote_code,
    )


def remaining_resource(
    *, planned: PlannedResource, record: SagaRecord, step: StepRecord
) -> RemainingResource:
    return RemainingResource(
        cluster_url=planned.cluster_url,
        resource_type=planned.resource_type,
        name=planned.name,
        uid=created_uid_or_none(record=record, step_key=planned.uid_step_key),
        last_error=public_code_and_message(error=step.last_error()),
    )


def public_code_and_message(*, error: StepError | None) -> str | None:
    return f"{public_code_of(internal_code=error.code)}: {error.message}" if error else None


def succeeded_operation(*, trace_id: str, database: DatabaseResult) -> Operation:
    return Operation(trace_id=trace_id, status=OperationStatus.SUCCEEDED, database=database)
