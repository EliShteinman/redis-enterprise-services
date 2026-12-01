from redis_enterprise_services.commands.step_errors import public_code_and_message
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.enums.saga import StepStatus
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import PlannedDeletion
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepRecord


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
