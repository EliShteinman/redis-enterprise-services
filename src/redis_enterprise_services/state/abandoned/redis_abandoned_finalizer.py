import logging
from datetime import timedelta
from typing import cast

from pydantic import TypeAdapter
from redis import Redis

from redis_enterprise_services.enums.operation import FinalizeAbandonedResult
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.recovery.abandoned_finalization import AbandonedFinalization
from redis_enterprise_services.recovery.abandoned_finalizer import AbandonedFinalizer
from redis_enterprise_services.state.abandoned.saga_json import expected_saga_json, interrupted_saga_json
from redis_enterprise_services.state.open_operations import open_set_command
from redis_enterprise_services.state.record_expiry import set_expiry_options, ttl_if_ended_cleanly
from redis_enterprise_services.state.redis_keys import RedisKeys
from redis_enterprise_services.state.script_calls.finalize_if_still_abandoned_call import (
    FinalizeIfStillAbandonedCall,
)
from redis_enterprise_services.state.script_runner.lua_script_runner import LuaScriptRunner

logger: logging.Logger = logging.getLogger(name=__name__)


class RedisAbandonedFinalizer(AbandonedFinalizer):
    def __init__(self, *, client: Redis, keys: RedisKeys, finished_record_ttl: timedelta) -> None:
        self._client: Redis = client
        self._keys: RedisKeys = keys
        self._finished_record_ttl: timedelta = finished_record_ttl
        self._finalize_if_still_abandoned: LuaScriptRunner[
            FinalizeIfStillAbandonedCall, FinalizeAbandonedResult
        ] = LuaScriptRunner(
            client=client,
            call_type=FinalizeIfStillAbandonedCall,
            result=TypeAdapter(FinalizeAbandonedResult),
        )

    def finalize_if_still_abandoned(self, *, finalization: AbandonedFinalization) -> FinalizeAbandonedResult:
        result: FinalizeAbandonedResult = self._finalize_if_still_abandoned.run(
            call=self._finalize_call(finalization=finalization)
        )
        logger.debug(msg=f"operation {finalization.operation.trace_id}: {result.value}")
        return result

    def _expiry_options(self, *, operation: Operation) -> str:
        return set_expiry_options(
            ttl=ttl_if_ended_cleanly(
                has_ended_cleanly=operation.has_ended_cleanly(), ttl=self._finished_record_ttl
            )
        )

    def _finalize_call(self, *, finalization: AbandonedFinalization) -> FinalizeIfStillAbandonedCall:
        operation: Operation = finalization.operation
        trace_id: str = operation.trace_id
        return FinalizeIfStillAbandonedCall(
            operation_key=self._keys.operation(trace_id=trace_id),
            open_set_key=self._keys.open_trace_ids(),
            heartbeat_key=self._keys.heartbeat(trace_id=trace_id),
            saga_record_key=self._keys.saga_record(saga_id=trace_id),
            held_locks_key=self._keys.held_locks(owner=trace_id),
            lock_keys=self._held_lock_keys(trace_id=trace_id) if finalization.releases_locks else [],
            operation_json=operation.model_dump_json(),
            trace_id=trace_id,
            operation_expiry=self._expiry_options(operation=operation),
            open_set_command=open_set_command(status=operation.status),
            interrupted_saga_json=interrupted_saga_json(saga=finalization.interrupted_saga),
            expected_saga_json=expected_saga_json(saga=finalization.expected_saga),
        )

    def _held_lock_keys(self, *, trace_id: str) -> list[str]:
        return sorted(cast(set[str], self._client.smembers(name=self._keys.held_locks(owner=trace_id))))
