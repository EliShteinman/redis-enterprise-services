from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.commands.database_results import created_uid_or_none
from redis_enterprise_services.commands.step_errors import public_code_and_message
from redis_enterprise_services.enums.saga import StepStatus
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepRecord


class PlannedStepRecord(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    planned: PlannedResource
    step: StepRecord


def remaining_not_rolled_back(
    *, planned: list[PlannedResource], record: SagaRecord
) -> list[RemainingResource]:
    return remaining_of(step_records=steps_still_applied(planned=planned, record=record), record=record)


def remaining_not_done(*, planned: list[PlannedResource], record: SagaRecord) -> list[RemainingResource]:
    return remaining_of(step_records=planned_steps_not_done(planned=planned, record=record), record=record)


def steps_still_applied(*, planned: list[PlannedResource], record: SagaRecord) -> list[PlannedStepRecord]:
    by_step_key: dict[str, PlannedResource] = {resource.step_key: resource for resource in planned}
    return [
        PlannedStepRecord(planned=by_step_key[step.key], step=step)
        for step in record.not_rolled_back_steps()
        if step.key in by_step_key
    ]


def planned_steps_not_done(*, planned: list[PlannedResource], record: SagaRecord) -> list[PlannedStepRecord]:
    return [
        PlannedStepRecord(planned=resource, step=step)
        for resource in planned
        if (step := record.step(key=resource.step_key)).status is not StepStatus.DONE
    ]


def remaining_of(*, step_records: list[PlannedStepRecord], record: SagaRecord) -> list[RemainingResource]:
    return [
        RemainingResource(
            cluster_url=item.planned.cluster_url,
            resource_type=item.planned.resource_type,
            name=item.planned.name,
            uid=uid_of(planned=item.planned, record=record),
            crdb_guid=item.planned.crdb_guid,
            last_error=public_code_and_message(error=item.step.last_error()),
        )
        for item in step_records
    ]


def uid_of(*, planned: PlannedResource, record: SagaRecord) -> int | None:
    if planned.uid_step_key is None:
        return planned.uid
    return created_uid_or_none(record=record, step_key=planned.uid_step_key)
