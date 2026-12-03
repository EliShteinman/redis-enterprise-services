from typing import ClassVar

from redis_enterprise_services.state.script_runner.script_call import ScriptCall
from redis_enterprise_services.state.script_runner.script_values import (
    ScriptArgument,
    ScriptKey,
    ScriptKeyList,
)


class ExampleCall(ScriptCall):
    script_name: ClassVar[str] = "example"

    first_key: ScriptKey
    first_argument: ScriptArgument
    more_keys: ScriptKeyList
    second_argument: ScriptArgument


CALL: ExampleCall = ExampleCall(
    first_key="key-1", first_argument="argument-1", more_keys=["key-2", "key-3"], second_argument="argument-2"
)


def test_the_keys_follow_the_field_order() -> None:
    assert CALL.script_keys() == ["key-1", "key-2", "key-3"]


def test_the_arguments_follow_the_field_order() -> None:
    assert CALL.script_arguments() == ["argument-1", "argument-2"]
