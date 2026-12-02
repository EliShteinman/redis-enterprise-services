from redis_enterprise_services.commands.step_errors import public_code_and_message
from redis_enterprise_services.enums.saga import StepStatus
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import PlannedDeletion
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepRecord


def remaining_deletions(
    *, planned_deletions: list[PlannedDeletion], record: SagaRecord
) -> list[RemainingResource]:
    return [
        remaining_deletion(planned=planned, step=step)
        for planned in planned_deletions
        if (step := record.step(key=planned.step_key)).status is not StepStatus.DONE
    ]


def remaining_deletion(*, planned: PlannedDeletion, step: StepRecord) -> RemainingResource:
    return RemainingResource(
        cluster_url=planned.deletion.cluster.api_url,
        resource_type=planned.resource_type,
        name=planned.deletion.name,
        uid=planned.deletion.uid,
        last_error=public_code_and_message(error=step.last_error()),
    )
