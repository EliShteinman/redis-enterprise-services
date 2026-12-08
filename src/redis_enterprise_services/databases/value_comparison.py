import json

from pydantic import JsonValue

from redis_enterprise_services.consts.databases import ORDER_INSENSITIVE_DATABASE_FIELDS
from redis_enterprise_services.enums.database import HeldValues


def held_values(
    *, current: dict[str, JsonValue], new_values: dict[str, JsonValue], old_values: dict[str, JsonValue]
) -> HeldValues:
    return held_values_of(
        holds_new=same_values(current=current, expected=new_values),
        holds_old=same_values(current=current, expected=old_values),
    )


def held_values_of(*, holds_new: bool, holds_old: bool) -> HeldValues:
    match (holds_new, holds_old):
        case (True, True):
            return HeldValues.BOTH
        case (True, False):
            return HeldValues.NEW
        case (False, True):
            return HeldValues.OLD
        case (False, False):
            return HeldValues.NEITHER


def same_values(*, current: dict[str, JsonValue], expected: dict[str, JsonValue]) -> bool:
    return current.keys() == expected.keys() and not fields_not_holding(current=current, expected=expected)


def fields_not_holding(*, current: dict[str, JsonValue], expected: dict[str, JsonValue]) -> list[str]:
    return [
        name
        for name, expected_value in expected.items()
        if name not in current
        or not same_field(
            current=current[name],
            expected=expected_value,
            ignore_order=name in ORDER_INSENSITIVE_DATABASE_FIELDS,
        )
    ]


def same_field(*, current: JsonValue, expected: JsonValue, ignore_order: bool) -> bool:
    if ignore_order and isinstance(current, list) and isinstance(expected, list):
        return sorted(map(canonical_json, current)) == sorted(map(canonical_json, expected))
    return canonical_json(current) == canonical_json(expected)


def canonical_json(value: JsonValue) -> str:
    return json.dumps(whole_numbers_as_int(value=value), sort_keys=True)


def whole_numbers_as_int(*, value: JsonValue) -> JsonValue:
    match value:
        case float() if value.is_integer():
            return int(value)
        case list():
            return [whole_numbers_as_int(value=item) for item in value]
        case dict():
            return {key: whole_numbers_as_int(value=item) for key, item in value.items()}
        case _:
            return value
