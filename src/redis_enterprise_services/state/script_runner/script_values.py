from typing import Annotated

from redis_enterprise_services.enums.redis_script import ScriptValueRole

ScriptKey = Annotated[str, ScriptValueRole.KEY]
ScriptKeyList = Annotated[list[str], ScriptValueRole.KEY]
ScriptArgument = Annotated[str, ScriptValueRole.ARGUMENT]
