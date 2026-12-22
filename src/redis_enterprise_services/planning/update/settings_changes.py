from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.databases.new_database import SHARDS_COUNT_FIELD
from redis_enterprise_services.databases.value_comparison import fields_not_holding
from redis_enterprise_services.exceptions.base import ErrorField
from redis_enterprise_services.exceptions.planning import InvalidChangeError, ValueAlreadyHeldError
from redis_enterprise_services.planning.spec.database_changes import DatabaseChanges
from redis_enterprise_services.planning.spec.database_defaults import (
    DATA_PERSISTENCE_FIELD,
    applies_to_persistence,
)


class CurrentSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, hide_input_in_errors=True)

    data_persistence: str
    shards_count: int
    can_become_sharded: bool = True
    sharding: bool
    values: dict[str, JsonValue]


class UnreachableChange(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    change: ErrorField
    reason: str


def ensure_reachable_changes(
    *, database_name: str, current: CurrentSettings, changes: DatabaseChanges
) -> None:
    unreachable: list[UnreachableChange] = unreachable_changes(current=current, changes=changes)
    if unreachable:
        raise invalid_change_error(database_name=database_name, unreachable=unreachable)
    already_held: list[ErrorField] = already_held_changes(current=current, changes=changes)
    if already_held:
        raise already_held_error(database_name=database_name, already_held=already_held)


def unreachable_changes(*, current: CurrentSettings, changes: DatabaseChanges) -> list[UnreachableChange]:
    return [
        *policies_of_another_persistence_mode(current=current, changes=changes),
        *shards_count_out_of_reach(current=current, changes=changes),
    ]


def policies_of_another_persistence_mode(
    *, current: CurrentSettings, changes: DatabaseChanges
) -> list[UnreachableChange]:
    requested: dict[str, JsonValue] = changes.requested_values
    if DATA_PERSISTENCE_FIELD in requested:
        return []
    return [
        UnreachableChange(
            change=change_of(field=field, current=current, requested=requested),
            reason=f"it applies to another data_persistence than the database's {current.data_persistence}",
        )
        for field in requested
        if not applies_to_persistence(field=field, mode=current.data_persistence)
    ]


def shards_count_out_of_reach(
    *, current: CurrentSettings, changes: DatabaseChanges
) -> list[UnreachableChange]:
    if not changes.shards_count:
        return []
    reason: str | None = shards_count_problem(current=current, requested_count=changes.shards_count)
    if not reason:
        return []
    change: ErrorField = change_of(
        field=SHARDS_COUNT_FIELD, current=current, requested=changes.requested_values
    )
    return [UnreachableChange(change=change, reason=reason)]


def shards_count_problem(*, current: CurrentSettings, requested_count: int) -> str | None:
    if requested_count < current.shards_count:
        return "Redis does not lower the shards count"
    if requested_count % current.shards_count:
        return f"Redis grows the shards count only to a multiple of the current {current.shards_count}"
    if requested_count > current.shards_count and not (current.sharding or current.can_become_sharded):
        return "Redis does not turn sharding on in an Active-Active database created without it"
    return None


def already_held_changes(*, current: CurrentSettings, changes: DatabaseChanges) -> list[ErrorField]:
    requested: dict[str, JsonValue] = changes.requested_values
    changing: list[str] = fields_not_holding(current=current.values, expected=requested)
    return [
        change_of(field=field, current=current, requested=requested)
        for field in requested
        if field not in changing
    ]


def change_of(*, field: str, current: CurrentSettings, requested: dict[str, JsonValue]) -> ErrorField:
    return ErrorField(field=field, current=current.values.get(field), requested=requested[field])


def invalid_change_error(*, database_name: str, unreachable: list[UnreachableChange]) -> InvalidChangeError:
    reasons: str = "; ".join(f"{item.change.field}: {item.reason}" for item in unreachable)
    return InvalidChangeError(
        message=f"{len(unreachable)} changes of database {database_name} cannot be reached from what it "
        f"holds: {reasons}",
        fields=[item.change for item in unreachable],
    )


def already_held_error(*, database_name: str, already_held: list[ErrorField]) -> ValueAlreadyHeldError:
    return ValueAlreadyHeldError(
        message=f"database {database_name} already holds what the request asks for "
        f"{[change.field for change in already_held]}",
        fields=already_held,
    )
