import logging
from typing import cast

from pydantic import ValidationError
from redis import Redis

from redis_enterprise_services.recovery.stored_saga import StoredSaga
from redis_enterprise_services.recovery.stored_saga_reader import StoredSagaReader
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.state.redis_keys import RedisKeys

logger: logging.Logger = logging.getLogger(name=__name__)


class RedisStoredSagaReader(StoredSagaReader):
    def __init__(self, *, client: Redis, keys: RedisKeys) -> None:
        self._client: Redis = client
        self._keys: RedisKeys = keys

    def find(self, *, trace_id: str) -> StoredSaga | None:
        raw: str | None = cast(str | None, self._client.get(name=self._keys.saga_record(saga_id=trace_id)))
        if raw is None:
            return None
        return StoredSaga(raw_json=raw, record=saga_record_or_none(trace_id=trace_id, raw_json=raw))


def saga_record_or_none(*, trace_id: str, raw_json: str) -> SagaRecord | None:
    try:
        return SagaRecord.model_validate_json(json_data=raw_json)
    except ValidationError:
        logger.exception(msg=f"the saga record of operation {trace_id} cannot be read")
        return None
