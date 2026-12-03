import logging
from uuid import UUID

from pydantic import ValidationError

from redis_enterprise_services.commands.database_results import created_uid_or_none
from redis_enterprise_services.commands.step_errors import public_code_and_message
from redis_enterprise_services.enums.saga import StepStatus
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.planning.keys import CRDB_STEP_KEY
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepRecord
from redis_enterprise_services.steps.crdb.create_crdb import CreatedCrdb

logger: logging.Logger = logging.getLogger(name=__name__)

type PlannedStepRecord = tuple[PlannedResource, StepRecord]


def not_rolled_back(*, planned: list[PlannedResource], record: SagaRecord) -> list[PlannedStepRecord]:
    by_step_key: dict[str, PlannedResource] = {resource.step_key: resource for resource in planned}
    return [
        (by_step_key[step.key], step) for step in record.not_rolled_back_steps() if step.key in by_step_key
    ]


def not_done(*, planned: list[PlannedResource], record: SagaRecord) -> list[PlannedStepRecord]:
    return [
        (resource, step)
        for resource in planned
        if (step := record.step(key=resource.step_key)).status is not StepStatus.DONE
    ]


def remaining_resources(*, left: list[PlannedStepRecord], record: SagaRecord) -> list[RemainingResource]:
    return [remaining_resource(planned=planned, step=step, record=record) for planned, step in left]


def remaining_resource(
    *, planned: PlannedResource, step: StepRecord, record: SagaRecord
) -> RemainingResource:
    return RemainingResource(
        cluster_url=planned.cluster_url,
        resource_type=planned.resource_type,
        name=planned.name,
        uid=planned.uid
        if planned.uid is not None
        else created_uid_or_none(record=record, step_key=planned.uid_step_key or planned.step_key),
        crdb_guid=planned.crdb_guid or created_crdb_guid_or_none(record=record, planned=planned),
        last_error=public_code_and_message(error=step.last_error()),
    )


def created_crdb_guid_or_none(*, record: SagaRecord, planned: PlannedResource) -> UUID | None:
    if planned.uid_step_key != CRDB_STEP_KEY:
        return None
    try:
        guid: str = CreatedCrdb.model_validate(obj=record.step(key=CRDB_STEP_KEY).result).guid
    except ValidationError:
        return None
    try:
        return UUID(guid)
    except ValueError:
        logger.warning(msg=f"step {CRDB_STEP_KEY} holds {guid!r}, which is not a CRDB guid")
        return None
