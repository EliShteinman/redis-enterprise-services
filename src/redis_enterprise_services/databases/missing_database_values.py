from pydantic import JsonValue

from redis_enterprise_services.consts.databases import (
    DATABASE_ENDPOINT_FIELDS,
    DATABASE_ENDPOINTS_FIELD,
    DATABASE_REQUIRED_FIELDS,
)
from redis_enterprise_services.databases.new_database import NewDatabase


def missing_database_values(*, values: dict[str, JsonValue]) -> list[str]:
    return [
        *missing_field_values(values=values),
        *missing_endpoint_values(endpoints=values.get(DATABASE_ENDPOINTS_FIELD)),
    ]


def missing_field_values(*, values: dict[str, JsonValue]) -> list[str]:
    return [
        name for name in [*NewDatabase.model_fields, *DATABASE_REQUIRED_FIELDS] if values.get(name) is None
    ]


def missing_endpoint_values(*, endpoints: JsonValue) -> list[str]:
    if not isinstance(endpoints, list) or not endpoints:
        return [DATABASE_ENDPOINTS_FIELD]
    return [
        f"{DATABASE_ENDPOINTS_FIELD}[{index}].{name}"
        for index, endpoint in enumerate(endpoints)
        for name in DATABASE_ENDPOINT_FIELDS
        if not isinstance(endpoint, dict) or is_empty(value=endpoint.get(name))
    ]


def is_empty(*, value: JsonValue) -> bool:
    return value is None or value == "" or value == []
