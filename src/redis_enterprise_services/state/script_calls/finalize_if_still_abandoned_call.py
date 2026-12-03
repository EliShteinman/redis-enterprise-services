from typing import ClassVar

from redis_enterprise_services.consts.state_values import NO_SAGA_JSON, OPERATION_STATUS_FIELD
from redis_enterprise_services.enums.operation import FinalizeAbandonedResult, OperationStatus
from redis_enterprise_services.state.script_runner.script_call import ScriptCall
from redis_enterprise_services.state.script_runner.script_values import (
    ScriptArgument,
    ScriptKey,
    ScriptKeyList,
)


class FinalizeIfStillAbandonedCall(ScriptCall):
    script_name: ClassVar[str] = "finalize_if_still_abandoned"
    lua_library_names: ClassVar[tuple[str, ...]] = ("set_with_expiry", "release_owned_locks")

    operation_key: ScriptKey
    open_set_key: ScriptKey
    heartbeat_key: ScriptKey
    saga_record_key: ScriptKey
    held_locks_key: ScriptKey
    lock_keys: ScriptKeyList
    operation_json: ScriptArgument
    trace_id: ScriptArgument
    operation_expiry: ScriptArgument
    open_set_command: ScriptArgument
    interrupted_saga_json: ScriptArgument
    expected_saga_json: ScriptArgument
    no_saga_json: ScriptArgument = NO_SAGA_JSON
    operation_status_field: ScriptArgument = OPERATION_STATUS_FIELD
    running_status: ScriptArgument = OperationStatus.RUNNING.value
    not_abandoned_result: ScriptArgument = FinalizeAbandonedResult.NOT_ABANDONED.value
    saga_changed_result: ScriptArgument = FinalizeAbandonedResult.SAGA_CHANGED.value
    finalized_result: ScriptArgument = FinalizeAbandonedResult.FINALIZED.value
    no_operation_record_result: ScriptArgument = FinalizeAbandonedResult.NO_OPERATION_RECORD.value
