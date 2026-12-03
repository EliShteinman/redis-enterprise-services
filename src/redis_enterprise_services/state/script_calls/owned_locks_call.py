from redis_enterprise_services.state.script_runner.script_call import ScriptCall
from redis_enterprise_services.state.script_runner.script_values import (
    ScriptArgument,
    ScriptKey,
    ScriptKeyList,
)


class OwnedLocksCall(ScriptCall):
    held_locks_key: ScriptKey
    lock_keys: ScriptKeyList
    owner: ScriptArgument
