import pytest
from pydantic import JsonValue

from redis_enterprise_services.config.redis_api_settings import DatabaseSettings
from redis_enterprise_services.config.service_config import ServiceConfig
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.steps.read_database import missing_database_values


@pytest.fixture
def settings(service_config: ServiceConfig) -> DatabaseSettings:
    return service_config.database


@pytest.fixture
def complete(settings: DatabaseSettings) -> dict[str, JsonValue]:
    values: dict[str, JsonValue] = {
        name: "set" for name in [*NewDatabase.model_fields, *settings.required_fields]
    }
    values[settings.endpoints_field] = [{name: "set" for name in settings.endpoint_fields}]
    return values


def test_a_complete_database_misses_nothing(
    complete: dict[str, JsonValue], settings: DatabaseSettings
) -> None:
    assert missing_database_values(values=complete, settings=settings) == []


def test_a_creation_field_without_a_value_is_missing(
    complete: dict[str, JsonValue], settings: DatabaseSettings
) -> None:
    complete["memory_size"] = None

    assert missing_database_values(values=complete, settings=settings) == ["memory_size"]


def test_a_database_without_endpoints_is_incomplete(
    complete: dict[str, JsonValue], settings: DatabaseSettings
) -> None:
    complete[settings.endpoints_field] = []

    assert missing_database_values(values=complete, settings=settings) == [settings.endpoints_field]


def test_an_endpoint_without_a_port_is_incomplete(
    complete: dict[str, JsonValue], settings: DatabaseSettings
) -> None:
    complete[settings.endpoints_field] = [{"dns_name": "d", "addr": ["10.0.0.1"]}]

    assert missing_database_values(values=complete, settings=settings) == [
        f"{settings.endpoints_field}[0].port"
    ]


def test_an_endpoint_with_no_address_is_incomplete(
    complete: dict[str, JsonValue], settings: DatabaseSettings
) -> None:
    complete[settings.endpoints_field] = [{"dns_name": "d", "port": 12000, "addr": []}]

    assert missing_database_values(values=complete, settings=settings) == [
        f"{settings.endpoints_field}[0].addr"
    ]
