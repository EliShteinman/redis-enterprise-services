from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.recovery.stored_saga import StoredSaga
from redis_enterprise_services.saga.contract.saga_record import SagaRecord


class AbandonedFinalization(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    operation: Operation
    expected_saga: StoredSaga | None
    interrupted_saga: SagaRecord | None
    releases_locks: bool
