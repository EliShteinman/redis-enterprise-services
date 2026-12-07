import logging
from datetime import timedelta

from redis import Redis

from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.contract.saga_record_writer import SagaRecordWriter
from redis_enterprise_services.state.record_expiry import expiry_seconds, ttl_if_ended_cleanly
from redis_enterprise_services.state.redis_keys import RedisKeys

logger: logging.Logger = logging.getLogger(name=__name__)


class RedisSagaRecordStore(SagaRecordWriter):
    def __init__(self, *, client: Redis, keys: RedisKeys, finished_record_ttl: timedelta) -> None:
        self._client: Redis = client
        self._keys: RedisKeys = keys
        self._finished_record_ttl: timedelta = finished_record_ttl

    def save(self, *, record: SagaRecord) -> None:
        self._write(record=record, ttl=None)
        logger.debug(msg=f"saga {record.saga_id} saved")

    def save_final(self, *, record: SagaRecord) -> None:
        ended_cleanly: bool = record.has_ended_cleanly()
        self._write(
            record=record,
            ttl=ttl_if_ended_cleanly(has_ended_cleanly=ended_cleanly, ttl=self._finished_record_ttl),
        )
        log_final_save(record=record, ended_cleanly=ended_cleanly)

    def _write(self, *, record: SagaRecord, ttl: timedelta | None) -> None:
        self._client.set(
            name=self._keys.saga_record(saga_id=record.saga_id),
            value=record.model_dump_json(),
            ex=expiry_seconds(ttl=ttl),
        )


def log_final_save(*, record: SagaRecord, ended_cleanly: bool) -> None:
    if ended_cleanly:
        logger.info(msg=f"saga {record.saga_id} stored as {record.status.value}")
        return
    logger.warning(msg=f"saga {record.saga_id} stored as {record.status.value}, kept without expiry")
