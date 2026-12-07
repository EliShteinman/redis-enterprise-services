import logging
from datetime import timedelta
from typing import cast

from pydantic import TypeAdapter
from redis import Redis

from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.operation_store import OperationStore
from redis_enterprise_services.state.open_operations import open_set_command
from redis_enterprise_services.state.readable_operation import readable_operation
from redis_enterprise_services.state.record_expiry import set_expiry_options, ttl_if_ended_cleanly
from redis_enterprise_services.state.redis_keys import RedisKeys
from redis_enterprise_services.state.script_calls.create_operation_if_absent_call import (
    CreateOperationIfAbsentCall,
)
from redis_enterprise_services.state.script_calls.save_operation_call import SaveOperationCall
from redis_enterprise_services.state.script_runner.lua_script_runner import LuaScriptRunner

logger: logging.Logger = logging.getLogger(name=__name__)


class RedisOperationStore(OperationStore):
    def __init__(
        self,
        *,
        client: Redis,
        keys: RedisKeys,
        finished_record_ttl: timedelta,
        heartbeat_ttl: timedelta,
    ) -> None:
        self._client: Redis = client
        self._keys: RedisKeys = keys
        self._finished_record_ttl: timedelta = finished_record_ttl
        self._heartbeat_expiry: str = set_expiry_options(ttl=heartbeat_ttl)
        self._create_if_absent: LuaScriptRunner[CreateOperationIfAbsentCall, str | None] = LuaScriptRunner(
            client=client, call_type=CreateOperationIfAbsentCall, result=TypeAdapter[str | None](str | None)
        )
        self._save: LuaScriptRunner[SaveOperationCall, bool] = LuaScriptRunner(
            client=client, call_type=SaveOperationCall, result=TypeAdapter(bool)
        )

    def create_if_absent(self, *, operation: Operation) -> Operation | None:
        existing: str | None = self._create_if_absent.run(call=self._create_call(operation=operation))
        if existing is None:
            logger.info(msg=f"operation {operation.trace_id} started")
            return None
        logger.info(msg=f"operation {operation.trace_id} already exists")
        return readable_operation(trace_id=operation.trace_id, stored_json=existing)

    def save(self, *, operation: Operation) -> None:
        self._save.run(call=self._save_call(operation=operation))
        logger.info(msg=f"operation {operation.trace_id} stored as {operation.status.value}")

    def find(self, *, trace_id: str) -> Operation | None:
        stored: str | None = cast(str | None, self._client.get(name=self._keys.operation(trace_id=trace_id)))
        if stored is None:
            logger.info(msg=f"operation {trace_id} is not known")
            return None
        return readable_operation(trace_id=trace_id, stored_json=stored)

    def _create_call(self, *, operation: Operation) -> CreateOperationIfAbsentCall:
        return CreateOperationIfAbsentCall(
            operation_key=self._keys.operation(trace_id=operation.trace_id),
            open_set_key=self._keys.open_trace_ids(),
            heartbeat_key=self._keys.heartbeat(trace_id=operation.trace_id),
            operation_json=operation.model_dump_json(),
            trace_id=operation.trace_id,
            open_set_command=open_set_command(status=operation.status),
            heartbeat_expiry=self._heartbeat_expiry,
        )

    def _save_call(self, *, operation: Operation) -> SaveOperationCall:
        return SaveOperationCall(
            operation_key=self._keys.operation(trace_id=operation.trace_id),
            open_set_key=self._keys.open_trace_ids(),
            operation_json=operation.model_dump_json(),
            trace_id=operation.trace_id,
            operation_expiry=set_expiry_options(
                ttl=ttl_if_ended_cleanly(
                    has_ended_cleanly=operation.has_ended_cleanly(), ttl=self._finished_record_ttl
                )
            ),
            open_set_command=open_set_command(status=operation.status),
        )
