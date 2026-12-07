from redis_enterprise_services.commands.step_errors import public_code_and_message
from redis_enterprise_services.enums.saga import StepStatus
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.deleted_object import DeletedObject
from redis_enterprise_services.planning.planned_resource import PlannedDeletion
from redis_enterprise_services.resources.models import DeletedResource
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepRecord


def deleted_objects(*, planned_deletions: list[PlannedDeletion], record: SagaRecord) -> list[DeletedObject]:
    return [
        deleted_object(planned=planned, step=step)
        for planned, step in planned_with_steps(planned_deletions=planned_deletions, record=record)
    ]


def deleted_object(*, planned: PlannedDeletion, step: StepRecord) -> DeletedObject:
    result: DeletedResource = DeletedResource.model_validate(step.result)
    return DeletedObject(
        cluster_url=planned.deletion.cluster.api_url,
        resource_type=planned.resource_type,
        uid=result.uid,
        name=result.name,
        already_gone=result.already_gone,
    )


def remaining_deletions(
    *, planned_deletions: list[PlannedDeletion], record: SagaRecord
) -> list[RemainingResource]:
    return [
        not_deleted_resource(planned=planned, step=step)
        for planned, step in planned_with_steps(planned_deletions=planned_deletions, record=record)
        if step.status is not StepStatus.DONE
    ]


def not_deleted_resource(*, planned: PlannedDeletion, step: StepRecord) -> RemainingResource:
    return RemainingResource(
        cluster_url=planned.deletion.cluster.api_url,
        resource_type=planned.resource_type,
        name=planned.deletion.name,
        uid=planned.deletion.uid,
        last_error=public_code_and_message(error=step.last_error()),
    )


def planned_with_steps(
    *, planned_deletions: list[PlannedDeletion], record: SagaRecord
) -> list[tuple[PlannedDeletion, StepRecord]]:
    return [(planned, record.step(key=planned.step_key)) for planned in planned_deletions]
