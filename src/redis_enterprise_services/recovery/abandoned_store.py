from typing import Protocol

from pydantic import BaseModel

from redis_enterprise_services.enums.operation import FinalizeAbandonedResult
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.saga.contract.saga_record import SagaRecord


class StoredSaga(BaseModel):
    raw_json: str
    record: SagaRecord | None


class AbandonedStore(Protocol):
    def abandoned_candidate_trace_ids(self) -> list[str]: ...

    def find_saga(self, *, trace_id: str) -> StoredSaga | None: ...

    def finalize_if_still_abandoned(
        self,
        *,
        operation: Operation,
        expected_saga: StoredSaga | None,
        interrupted_saga: SagaRecord | None,
        release_locks: bool,
    ) -> FinalizeAbandonedResult: ...
