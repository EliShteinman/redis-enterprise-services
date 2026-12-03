from pydantic import TypeAdapter
from redis import Redis
from redis.commands.core import Script

from redis_enterprise_services.state.script_runner.lua_script_source import lua_script_source
from redis_enterprise_services.state.script_runner.script_call import ScriptCall


class LuaScriptRunner[CallT: ScriptCall, ResultT]:
    def __init__(self, *, client: Redis, call_type: type[CallT], result: TypeAdapter[ResultT]) -> None:
        self._script: Script = client.register_script(
            script=lua_script_source(
                script_name=call_type.script_name, library_names=call_type.lua_library_names
            )
        )
        self._result: TypeAdapter[ResultT] = result

    def run(self, *, call: CallT) -> ResultT:
        return self._result.validate_python(
            self._script(keys=call.script_keys(), args=call.script_arguments())
        )
