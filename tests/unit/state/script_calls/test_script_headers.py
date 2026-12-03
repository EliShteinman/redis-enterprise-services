import re

import pytest

from redis_enterprise_services.enums.redis_script import ScriptValueRole
from redis_enterprise_services.state.script_calls.acquire_all_or_return_holder_call import (
    AcquireAllOrReturnHolderCall,
)
from redis_enterprise_services.state.script_calls.create_operation_if_absent_call import (
    CreateOperationIfAbsentCall,
)
from redis_enterprise_services.state.script_calls.finalize_if_still_abandoned_call import (
    FinalizeIfStillAbandonedCall,
)
from redis_enterprise_services.state.script_calls.mark_all_alive_call import MarkAllAliveCall
from redis_enterprise_services.state.script_calls.release_owned_call import ReleaseOwnedCall
from redis_enterprise_services.state.script_calls.save_operation_call import SaveOperationCall
from redis_enterprise_services.state.script_runner.lua_script_source import lua_script_source
from redis_enterprise_services.state.script_runner.script_call import ScriptCall

CALL_TYPES: list[type[ScriptCall]] = [
    AcquireAllOrReturnHolderCall,
    CreateOperationIfAbsentCall,
    FinalizeIfStillAbandonedCall,
    MarkAllAliveCall,
    ReleaseOwnedCall,
    SaveOperationCall,
]
HEADER_NAME_PATTERN_BY_ROLE: dict[ScriptValueRole, re.Pattern[str]] = {
    ScriptValueRole.KEY: re.compile(r"^local (\w+) = (?:KEYS\[\d+\]|\{unpack\(KEYS, \d+\)\}|KEYS)$", re.M),
    ScriptValueRole.ARGUMENT: re.compile(r"^local (\w+) = ARGV\[\d+\]$", re.M),
}
POSITION_PATTERN_BY_ROLE: dict[ScriptValueRole, re.Pattern[str]] = {
    ScriptValueRole.KEY: re.compile(r"KEYS(?:\[|, )(\d+)"),
    ScriptValueRole.ARGUMENT: re.compile(r"ARGV\[(\d+)\]"),
}


def field_names(*, call_type: type[ScriptCall], role: ScriptValueRole) -> list[str]:
    return [name for name, field in call_type.model_fields.items() if role in field.metadata]


def script_source(*, call_type: type[ScriptCall]) -> str:
    return lua_script_source(script_name=call_type.script_name, library_names=call_type.lua_library_names)


@pytest.mark.parametrize(argnames="role", argvalues=list(ScriptValueRole))
@pytest.mark.parametrize(argnames="call_type", argvalues=CALL_TYPES)
def test_the_lua_header_names_the_values_as_the_call_model_does(
    call_type: type[ScriptCall], role: ScriptValueRole
) -> None:
    assert HEADER_NAME_PATTERN_BY_ROLE[role].findall(script_source(call_type=call_type)) == field_names(
        call_type=call_type, role=role
    )


@pytest.mark.parametrize(argnames="role", argvalues=list(ScriptValueRole))
@pytest.mark.parametrize(argnames="call_type", argvalues=CALL_TYPES)
def test_the_lua_header_reads_the_values_in_order(call_type: type[ScriptCall], role: ScriptValueRole) -> None:
    source: str = script_source(call_type=call_type)
    positions: list[int] = [int(position) for position in POSITION_PATTERN_BY_ROLE[role].findall(source)]

    assert positions == list(range(1, len(positions) + 1))
