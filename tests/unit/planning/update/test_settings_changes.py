import pytest
from pydantic import JsonValue, ValidationError

from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.exceptions.base import ErrorField
from redis_enterprise_services.exceptions.planning import InvalidChangeError, ValueAlreadyHeldError
from redis_enterprise_services.planning.spec.database_changes import DatabaseChanges
from redis_enterprise_services.planning.update.database_settings_check import current_settings_of
from redis_enterprise_services.planning.update.settings_changes import (
    CurrentSettings,
    ensure_reachable_changes,
)

SHARDED_AOF_VALUES: dict[str, JsonValue] = {
    "data_persistence": "aof",
    "aof_policy": "appendfsync-every-sec",
    "sharding": True,
    "shards_count": 2,
    "eviction_policy": "volatile-lru",
    "memory_size": 1073741824,
}


def current_settings(**overrides: JsonValue) -> CurrentSettings:
    return current_settings_of(
        uid=7, held=DatabaseFields.model_validate(obj={**SHARDED_AOF_VALUES, **overrides})
    )


def changes(**values: JsonValue) -> DatabaseChanges:
    return DatabaseChanges.model_validate(obj=values)


@pytest.mark.parametrize(
    argnames=("current", "requested"),
    argvalues=[
        pytest.param(current_settings(), changes(shards_count=1), id="shards_count_down"),
        pytest.param(current_settings(), changes(shards_count=3), id="shards_count_not_a_multiple"),
        pytest.param(
            current_settings(data_persistence="snapshot"),
            changes(aof_policy="appendfsync-always"),
            id="policy_of_another_persistence_mode",
        ),
        pytest.param(
            current_settings(sharding=False, shards_count=1).model_copy(update={"can_become_sharded": False}),
            changes(shards_count=2),
            id="sharding_of_an_active_active_database_created_without_it",
        ),
    ],
)
def test_a_value_out_of_reach_of_the_current_one_is_an_invalid_change(
    current: CurrentSettings, requested: DatabaseChanges
) -> None:
    with pytest.raises(expected_exception=InvalidChangeError):
        ensure_reachable_changes(database_name="orders", current=current, changes=requested)


def test_an_invalid_change_names_the_field_with_its_current_and_requested_values() -> None:
    with pytest.raises(expected_exception=InvalidChangeError) as raised:
        ensure_reachable_changes(
            database_name="orders", current=current_settings(), changes=changes(shards_count=1)
        )

    assert raised.value.fields == [ErrorField(field="shards_count", current=2, requested=1)]


def test_a_requested_value_the_database_already_holds_is_refused_even_beside_a_real_change() -> None:
    with pytest.raises(expected_exception=ValueAlreadyHeldError) as raised:
        ensure_reachable_changes(
            database_name="orders",
            current=current_settings(),
            changes=changes(eviction_policy="volatile-lru", memory_size=2147483648),
        )

    assert raised.value.fields == [
        ErrorField(field="eviction_policy", current="volatile-lru", requested="volatile-lru")
    ]


def test_a_policy_left_from_a_mode_that_is_off_is_not_already_held() -> None:
    ensure_reachable_changes(
        database_name="orders",
        current=current_settings(data_persistence="disabled"),
        changes=changes(data_persistence="aof", aof_policy="appendfsync-every-sec"),
    )


def test_reachable_changes_pass() -> None:
    ensure_reachable_changes(
        database_name="orders",
        current=current_settings(),
        changes=changes(shards_count=4, data_persistence="snapshot", eviction_policy="allkeys-lru"),
    )


@pytest.mark.parametrize(
    argnames=("field", "value"),
    argvalues=[
        ("name", "orders"),
        ("version", "8.4"),
        ("sharding", True),
        ("shard_key_regex", [{"regex": "(?<tag>.*)"}]),
    ],
)
def test_a_field_that_is_not_edited_is_refused_in_the_request(field: str, value: JsonValue) -> None:
    with pytest.raises(expected_exception=ValidationError):
        changes(memory_size=2147483648, **{field: value})
