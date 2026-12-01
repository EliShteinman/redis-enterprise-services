from redis_enterprise_services.operations.results.deleted_object import DeletedObject
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import PlannedDeletion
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
