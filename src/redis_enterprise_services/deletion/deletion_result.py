from redis_enterprise_services.commands.step_errors import public_code_and_message
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.enums.saga import StepStatus
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.deleted_object import DeletedObject
from redis_enterprise_services.planning.single_site_deletion_planner import PlannedDeletion
from redis_enterprise_services.resources.models import DeletedResource
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepRecord


def deleted_objects(*, planned_deletions: list[PlannedDeletion], record: SagaRecord) -> list[DeletedObject]:
    return [
        deleted_object(planned=planned, step=record.step(key=planned.step_key))
        for planned in planned_deletions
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
    *, planned_deletions: list[PlannedDeletion], record: SagaRecord, errors: ErrorSettings
) -> list[RemainingResource]:
    remaining: list[RemainingResource] = []
    for planned in planned_deletions:
        step: StepRecord = record.step(key=planned.step_key)
        if step.status is not StepStatus.DONE:
            remaining.append(
                RemainingResource(
                    cluster_url=planned.deletion.cluster.api_url,
                    resource_type=planned.resource_type,
                    name=planned.deletion.name,
                    uid=planned.deletion.uid,
                    last_error=public_code_and_message(errors=errors, error=step.last_error()),
                )
            )
    return remaining
