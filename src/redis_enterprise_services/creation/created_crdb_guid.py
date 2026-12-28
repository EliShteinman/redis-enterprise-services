import logging
from operator import is_not_none
from uuid import UUID

from pydantic import ValidationError

from redis_enterprise_services.dtos.steps.created_crdb import CreatedCrdb
from redis_enterprise_services.planning.keys import CRDB_STEP_KEY
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepRecord

logger: logging.Logger = logging.getLogger(name=__name__)


def created_crdb_guid(*, record: SagaRecord) -> str:
    return record.result_of(key=CRDB_STEP_KEY, result_type=CreatedCrdb).guid


def created_crdb_guid_or_none(*, record: SagaRecord) -> UUID | None:
    guid: str | None = created_crdb_guid_unless_missing(record=record)
    return crdb_guid_unless_malformed(guid=guid) if is_not_none(guid) else None


def created_crdb_guid_unless_missing(*, record: SagaRecord) -> str | None:
    crdb_step: StepRecord | None = record.find_step(key=CRDB_STEP_KEY)
    if not crdb_step:
        return None
    try:
        return CreatedCrdb.model_validate(obj=crdb_step.result).guid
    except ValidationError:
        return None


def crdb_guid_unless_malformed(*, guid: str) -> UUID | None:
    try:
        return UUID(guid)
    except ValueError:
        logger.warning(msg=f"step {CRDB_STEP_KEY} holds {guid!r}, which is not a CRDB guid")
        return None
