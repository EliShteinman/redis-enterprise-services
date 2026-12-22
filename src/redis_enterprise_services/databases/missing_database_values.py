from redis_enterprise_services.consts.databases import (
    DATABASE_ENDPOINT_FIELDS,
    DATABASE_ENDPOINTS_FIELD,
    DATABASE_REQUIRED_FIELDS,
)
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseEndpoint, DatabaseFields


def missing_database_values(*, values: DatabaseFields) -> list[str]:
    return [*missing_field_values(values=values), *missing_endpoint_values(endpoints=values.endpoints)]


def missing_field_values(*, values: DatabaseFields) -> list[str]:
    held: list[str] = values.set_fields()
    return [name for name in [*NewDatabase.model_fields, *DATABASE_REQUIRED_FIELDS] if name not in held]


def missing_endpoint_values(*, endpoints: list[DatabaseEndpoint] | None) -> list[str]:
    if not endpoints:
        return [DATABASE_ENDPOINTS_FIELD]
    return [
        f"{DATABASE_ENDPOINTS_FIELD}[{index}].{name}"
        for index, endpoint in enumerate(endpoints)
        for name in DATABASE_ENDPOINT_FIELDS
        if getattr(endpoint, name) in (None, "", [])
    ]
