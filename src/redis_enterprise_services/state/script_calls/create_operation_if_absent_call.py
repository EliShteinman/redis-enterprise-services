from typing import ClassVar

from redis_enterprise_services.consts.state_values import HEARTBEAT_VALUE
from redis_enterprise_services.state.script_runner.script_call import ScriptCall
from redis_enterprise_services.state.script_runner.script_values import ScriptArgument, ScriptKey


class CreateOperationIfAbsentCall(ScriptCall):
    script_name: ClassVar[str] = "create_operation_if_absent"
    lua_library_names: ClassVar[tuple[str, ...]] = ("set_with_expiry",)

    operation_key: ScriptKey
    open_set_key: ScriptKey
    heartbeat_key: ScriptKey
    operation_json: ScriptArgument
    trace_id: ScriptArgument
    open_set_command: ScriptArgument
    heartbeat_value: ScriptArgument = HEARTBEAT_VALUE
    heartbeat_expiry: ScriptArgument
