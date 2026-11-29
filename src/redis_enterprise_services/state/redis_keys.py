from redis_enterprise_services.config.service.state_settings import StateKeyTemplates


class RedisKeys:
    def __init__(self, *, key_prefix: str, templates: StateKeyTemplates) -> None:
        self._key_prefix: str = key_prefix
        self._templates: StateKeyTemplates = templates

    def saga_record(self, *, saga_id: str) -> str:
        return self._key_prefix + self._templates.saga_record.format(saga_id=saga_id)

    def operation(self, *, trace_id: str) -> str:
        return self._key_prefix + self._templates.operation.format(trace_id=trace_id)

    def heartbeat(self, *, trace_id: str) -> str:
        return self._key_prefix + self._templates.heartbeat.format(trace_id=trace_id)

    def open_trace_ids(self) -> str:
        return self._key_prefix + self._templates.open_trace_ids

    def lock(self, *, lock_key: str) -> str:
        return self._key_prefix + self._templates.lock.format(lock_key=lock_key)

    def held_locks(self, *, owner: str) -> str:
        return self._key_prefix + self._templates.held_locks.format(owner=owner)
