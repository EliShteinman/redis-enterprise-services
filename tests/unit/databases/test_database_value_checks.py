import pytest

from redis_enterprise_services.databases.database_value_checks import raise_if_values_differ
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.exceptions.cluster import ValuesNotHeldError

EXPECTED: DatabaseFields = DatabaseFields(memory_size=2048)


def test_a_database_that_differs_from_what_was_set_is_not_holding_its_values() -> None:
    with pytest.raises(ValuesNotHeldError):
        raise_if_values_differ(uid=7, values=DatabaseFields(memory_size=1024), expected_values=EXPECTED)


def test_a_database_holding_what_was_set_passes() -> None:
    raise_if_values_differ(uid=7, values=DatabaseFields(memory_size=2048), expected_values=EXPECTED)
