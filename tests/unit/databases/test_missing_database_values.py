import pytest
from pydantic import JsonValue

from redis_enterprise_services.consts.databases import (
    DATABASE_ENDPOINT_FIELDS,
    DATABASE_ENDPOINTS_FIELD,
    DATABASE_REQUIRED_FIELDS,
)
from redis_enterprise_services.databases.missing_database_values import missing_database_values
from redis_enterprise_services.databases.new_database import NewDatabase


@pytest.fixture
def complete() -> dict[str, JsonValue]:
    values: dict[str, JsonValue] = {
        name: "set" for name in [*NewDatabase.model_fields, *DATABASE_REQUIRED_FIELDS]
    }
    values[DATABASE_ENDPOINTS_FIELD] = [{name: "set" for name in DATABASE_ENDPOINT_FIELDS}]
    return values


def test_a_complete_database_misses_nothing(complete: dict[str, JsonValue]) -> None:
    assert missing_database_values(values=complete) == []


def test_a_creation_field_without_a_value_is_missing(complete: dict[str, JsonValue]) -> None:
    complete["memory_size"] = None

    assert missing_database_values(values=complete) == ["memory_size"]


def test_a_database_without_endpoints_is_incomplete(complete: dict[str, JsonValue]) -> None:
    complete[DATABASE_ENDPOINTS_FIELD] = []

    assert missing_database_values(values=complete) == [DATABASE_ENDPOINTS_FIELD]


def test_an_endpoint_without_a_port_is_incomplete(complete: dict[str, JsonValue]) -> None:
    complete[DATABASE_ENDPOINTS_FIELD] = [{"dns_name": "d", "addr": ["10.0.0.1"]}]

    assert missing_database_values(values=complete) == [f"{DATABASE_ENDPOINTS_FIELD}[0].port"]


def test_an_endpoint_with_no_address_is_incomplete(complete: dict[str, JsonValue]) -> None:
    complete[DATABASE_ENDPOINTS_FIELD] = [{"dns_name": "d", "port": 12000, "addr": []}]

    assert missing_database_values(values=complete) == [f"{DATABASE_ENDPOINTS_FIELD}[0].addr"]
