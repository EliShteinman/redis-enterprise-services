from typing import cast

from redis import Redis

from redis_enterprise_services.recovery.abandoned_candidates import AbandonedCandidates
from redis_enterprise_services.state.redis_keys import RedisKeys


class RedisAbandonedCandidates(AbandonedCandidates):
    def __init__(self, *, client: Redis, keys: RedisKeys) -> None:
        self._client: Redis = client
        self._keys: RedisKeys = keys

    def trace_ids(self) -> list[str]:
        return sorted(
            trace_id for trace_id in self._open_trace_ids() if not self._has_heartbeat(trace_id=trace_id)
        )

    def _open_trace_ids(self) -> set[str]:
        return cast(set[str], self._client.smembers(name=self._keys.open_trace_ids()))

    def _has_heartbeat(self, *, trace_id: str) -> bool:
        return bool(self._client.exists(self._keys.heartbeat(trace_id=trace_id)))
