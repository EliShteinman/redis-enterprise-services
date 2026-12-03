from typing import Protocol

from redis_enterprise_services.recovery.stored_saga import StoredSaga


class StoredSagaReader(Protocol):
    def find(self, *, trace_id: str) -> StoredSaga | None: ...
