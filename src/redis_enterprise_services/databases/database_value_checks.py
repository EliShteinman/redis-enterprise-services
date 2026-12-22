from redis_enterprise_services.databases.missing_database_values import missing_database_values
from redis_enterprise_services.databases.value_comparison import fields_not_holding
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.exceptions.cluster import (
    IncompleteClusterObjectError,
    UnrestorableFieldsError,
    ValuesNotHeldError,
)


def raise_if_values_are_missing(*, uid: int, values: DatabaseFields) -> None:
    missing: list[str] = missing_database_values(values=values)
    if missing:
        raise IncompleteClusterObjectError(message=f"database {uid} came back without a value for {missing}")


def raise_if_values_differ(*, uid: int, values: DatabaseFields, expected_values: DatabaseFields) -> None:
    differing: list[str] = fields_not_holding(current=values, expected=expected_values)
    if differing:
        raise ValuesNotHeldError(message=f"database {uid} does not hold what was set for {differing}")


def raise_if_fields_are_unset(*, uid: int, field_names: list[str], values: DatabaseFields) -> None:
    unset: set[str] = set(field_names) - set(values.set_fields())
    if unset:
        raise UnrestorableFieldsError(
            message=f"fields {sorted(unset)} are not set on database {uid}, cannot restore"
        )
