import logging
from datetime import timedelta

from pydantic import TypeAdapter
from redis import Redis

from redis_enterprise_services.liveness.heartbeat_store import HeartbeatStore
from redis_enterprise_services.state.record_expiry import set_expiry_options
from redis_enterprise_services.state.redis_keys import RedisKeys
from redis_enterprise_services.state.script_calls.mark_all_alive_call import MarkAllAliveCall
from redis_enterprise_services.state.script_runner.lua_script_runner import LuaScriptRunner

logger: logging.Logger = logging.getLogger(name=__name__)


class RedisHeartbeatStore(HeartbeatStore):
    def __init__(self, *, client: Redis, keys: RedisKeys, heartbeat_ttl: timedelta) -> None:
        self._client: Redis = client
        self._keys: RedisKeys = keys
        self._heartbeat_expiry: str = set_expiry_options(ttl=heartbeat_ttl)
        self._mark_all_alive: LuaScriptRunner[MarkAllAliveCall, bool] = LuaScriptRunner(
            client=client, call_type=MarkAllAliveCall, result=TypeAdapter(bool)
        )

    def mark_alive(self, *, trace_ids: list[str]) -> None:
        self._mark_all_alive.run(
            call=MarkAllAliveCall(
                heartbeat_keys=[self._keys.heartbeat(trace_id=trace_id) for trace_id in trace_ids],
                heartbeat_expiry=self._heartbeat_expiry,
            )
        )
        logger.debug(msg=f"{len(trace_ids)} operations marked alive")

    def delete(self, *, trace_id: str) -> None:
        self._client.delete(self._keys.heartbeat(trace_id=trace_id))
        logger.debug(msg=f"heartbeat of {trace_id} deleted")
