from collections.abc import Sequence

from pydantic import BaseModel

from redis_enterprise_services.databases.new_database import (
    DATA_PERSISTENCE_FIELD,
    PERSISTENCE_MODE_BY_FIELD,
)
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster


def differing_defaults_error(
    *, defaults: str, differing: list[str], clusters: list[ConfiguredCluster]
) -> ConfigurationError:
    return ConfigurationError(
        message=f"the {defaults} defaults give {differing} different values on "
        f"{[cluster.fqdn for cluster in clusters]}"
    )


def differing_fields(*, values: Sequence[BaseModel]) -> list[str]:
    first: BaseModel = values[0]
    return sorted(
        name
        for name in type(first).model_fields
        if any(getattr(value, name) != getattr(first, name) for value in values)
    )


def database_differences_to_report(*, differing: list[str]) -> list[str]:
    if DATA_PERSISTENCE_FIELD in differing:
        return [name for name in differing if name not in PERSISTENCE_MODE_BY_FIELD]
    return differing
