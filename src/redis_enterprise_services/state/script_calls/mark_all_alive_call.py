from typing import ClassVar

from redis_enterprise_services.consts.state_values import HEARTBEAT_VALUE
from redis_enterprise_services.state.script_runner.script_call import ScriptCall
from redis_enterprise_services.state.script_runner.script_values import ScriptArgument, ScriptKeyList


class MarkAllAliveCall(ScriptCall):
    script_name: ClassVar[str] = "mark_all_alive"
    lua_library_names: ClassVar[tuple[str, ...]] = ("set_with_expiry",)

    heartbeat_keys: ScriptKeyList
    heartbeat_value: ScriptArgument = HEARTBEAT_VALUE
    heartbeat_expiry: ScriptArgument
