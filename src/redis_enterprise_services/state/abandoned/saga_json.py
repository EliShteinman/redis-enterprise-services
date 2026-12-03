from redis_enterprise_services.consts.state_values import NO_SAGA_JSON
from redis_enterprise_services.recovery.stored_saga import StoredSaga
from redis_enterprise_services.saga.contract.saga_record import SagaRecord


def expected_saga_json(*, saga: StoredSaga | None) -> str:
    return NO_SAGA_JSON if saga is None else saga.raw_json


def interrupted_saga_json(*, saga: SagaRecord | None) -> str:
    return NO_SAGA_JSON if saga is None else saga.model_dump_json()
