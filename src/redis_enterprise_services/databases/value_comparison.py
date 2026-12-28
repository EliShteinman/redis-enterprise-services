from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.enums.database import HeldValues


def held_values(
    *, current: DatabaseFields, new_values: DatabaseFields, old_values: DatabaseFields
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


def same_values(*, current: DatabaseFields, expected: DatabaseFields) -> bool:
    return current.with_sorted_permissions() == expected.with_sorted_permissions()


def fields_not_holding(*, current: DatabaseFields, expected: DatabaseFields) -> list[str]:
    held: DatabaseFields = current.with_sorted_permissions()
    wanted: DatabaseFields = expected.with_sorted_permissions()
    return [name for name in wanted.filled_field_names() if getattr(held, name) != getattr(wanted, name)]
