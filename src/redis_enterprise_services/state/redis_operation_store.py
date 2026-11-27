import logging
from datetime import timedelta
from typing import cast

from pydantic import ValidationError
from redis import Redis
from redis.commands.core import Script

from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.exceptions.operation import UnreadableOperationRecordError
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.operation_store import OperationStore
from redis_enterprise_services.state.record_expiry import NO_EXPIRY_ARGUMENT, finished_ttl, ttl_argument
from redis_enterprise_services.state.redis_keys import RedisKeys

logger: logging.Logger = logging.getLogger(name=__name__)

CREATE_IF_ABSENT: str = """
local existing = redis.call('GET', KEYS[1])
if existing then
    return existing
end
redis.call('SET', KEYS[1], ARGV[1])
redis.call('SADD', KEYS[2], ARGV[2])
redis.call('SET', KEYS[3], 'alive', 'EX', ARGV[3])
return false
"""

SAVE_TRACKED_OPERATION: str = f"""
local record_key, tracking_set_key = KEYS[1], KEYS[2]
local record_json, member, ttl_seconds, tracked = ARGV[1], ARGV[2], ARGV[3], ARGV[4]
if ttl_seconds == '{NO_EXPIRY_ARGUMENT}' then
    redis.call('SET', record_key, record_json)
else
    redis.call('SET', record_key, record_json, 'EX', ttl_seconds)
end
if tracked == '1' then
    redis.call('SADD', tracking_set_key, member)
else
    redis.call('SREM', tracking_set_key, member)
end
return true
"""


class RedisOperationStore(OperationStore):
    def __init__(
        self,
        *,
        client: Redis,
        keys: RedisKeys,
        finished_ttl: timedelta,
        heartbeat_ttl: timedelta,
    ) -> None:
        self._client: Redis = client
        self._keys: RedisKeys = keys
        self._finished_ttl: timedelta = finished_ttl
        self._heartbeat_ttl: timedelta = heartbeat_ttl
        self._create_if_absent_script: Script = client.register_script(script=CREATE_IF_ABSENT)
        self._save_tracked_operation: Script = client.register_script(script=SAVE_TRACKED_OPERATION)

    def create_if_absent(self, *, operation: Operation) -> Operation | None:
        existing: str | None = self._create_if_absent_script(
            keys=[
                self._keys.operation(trace_id=operation.trace_id),
                self._keys.open_trace_ids(),
                self._keys.heartbeat(trace_id=operation.trace_id),
            ],
            args=[operation.model_dump_json(), operation.trace_id, ttl_argument(ttl=self._heartbeat_ttl)],
        )
        if existing is None:
            logger.info(msg=f"operation {operation.trace_id} started")
            return None
        logger.info(msg=f"operation {operation.trace_id} already exists")
        return readable_operation(trace_id=operation.trace_id, stored_json=existing)

    def save(self, *, operation: Operation) -> None:
        ttl: timedelta | None = finished_ttl(
            has_ended_cleanly=operation.has_ended_cleanly(), ttl=self._finished_ttl
        )
        self._save_tracked_operation(
            keys=[self._keys.operation(trace_id=operation.trace_id), self._keys.open_trace_ids()],
            args=[
                operation.model_dump_json(),
                operation.trace_id,
                ttl_argument(ttl=ttl),
                "1" if operation.status is OperationStatus.RUNNING else "0",
            ],
        )
        logger.info(msg=f"operation {operation.trace_id} stored as {operation.status.value}")

    def find(self, *, trace_id: str) -> Operation | None:
        stored: str | None = cast(str | None, self._client.get(name=self._keys.operation(trace_id=trace_id)))
        if stored is None:
            logger.info(msg=f"operation {trace_id} is not known")
            return None
        return readable_operation(trace_id=trace_id, stored_json=stored)


def readable_operation(*, trace_id: str, stored_json: str) -> Operation:
    try:
        return Operation.model_validate_json(json_data=stored_json)
    except ValidationError as error:
        raise UnreadableOperationRecordError(
            message=f"the record of operation {trace_id} cannot be read"
        ) from error
