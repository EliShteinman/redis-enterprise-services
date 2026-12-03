from redis_enterprise_services.consts.state_keys import (
    HEARTBEAT_KEY,
    HELD_LOCKS_KEY,
    LOCK_KEY,
    OPEN_TRACE_IDS_KEY,
    OPERATION_KEY,
    SAGA_RECORD_KEY,
)


class RedisKeys:
    def __init__(self, *, key_prefix: str) -> None:
        self._key_prefix: str = key_prefix

    def saga_record(self, *, saga_id: str) -> str:
        return self._key_prefix + SAGA_RECORD_KEY.format(saga_id=saga_id)

    def operation(self, *, trace_id: str) -> str:
        return self._key_prefix + OPERATION_KEY.format(trace_id=trace_id)

    def heartbeat(self, *, trace_id: str) -> str:
        return self._key_prefix + HEARTBEAT_KEY.format(trace_id=trace_id)

    def open_trace_ids(self) -> str:
        return self._key_prefix + OPEN_TRACE_IDS_KEY

    def lock(self, *, lock_key: str) -> str:
        return self._key_prefix + LOCK_KEY.format(lock_key=lock_key)

    def held_locks(self, *, owner: str) -> str:
        return self._key_prefix + HELD_LOCKS_KEY.format(owner=owner)
