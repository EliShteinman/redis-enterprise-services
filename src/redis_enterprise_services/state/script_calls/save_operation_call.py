from typing import ClassVar

from redis_enterprise_services.state.script_runner.script_call import ScriptCall
from redis_enterprise_services.state.script_runner.script_values import ScriptArgument, ScriptKey


class SaveOperationCall(ScriptCall):
    script_name: ClassVar[str] = "save_operation"
    lua_library_names: ClassVar[tuple[str, ...]] = ("set_with_expiry",)

    operation_key: ScriptKey
    open_set_key: ScriptKey
    operation_json: ScriptArgument
    trace_id: ScriptArgument
    operation_expiry: ScriptArgument
    open_set_command: ScriptArgument
