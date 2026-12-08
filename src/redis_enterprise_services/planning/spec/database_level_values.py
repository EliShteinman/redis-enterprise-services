from pydantic import JsonValue

from redis_enterprise_services.config.defaults.database_defaults_settings import ValuesByPersistence
from redis_enterprise_services.databases.new_database import (
    SHARD_KEY_REGEX_FIELD,
    SHARDING_FIELD,
    SHARDING_OFF_CONTRADICTION,
    SHARDS_COUNT_FIELD,
    contradicts_sharding_off,
)
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.models.database_values import DatabaseValues


def explicit_values(*, values: DatabaseValues) -> dict[str, JsonValue]:
    return values.model_dump(mode="json", exclude_none=True)


def checked_level_values(*, level: DatabaseValues) -> dict[str, JsonValue]:
    values: dict[str, JsonValue] = explicit_values(values=level)
    reject_sharding_off_with_sharding_values(values=values)
    return values


def explicit_values_by_mode(*, values_by_mode: ValuesByPersistence) -> dict[str, dict[str, JsonValue]]:
    return {mode: explicit_values(values=values) for mode, values in values_by_mode.items()}


def reject_sharding_off_with_sharding_values(*, values: dict[str, JsonValue]) -> None:
    if contradicts_sharding_off(
        sharding=values.get(SHARDING_FIELD),
        shard_key_regex=values.get(SHARD_KEY_REGEX_FIELD),
        shards_count=values.get(SHARDS_COUNT_FIELD),
    ):
        raise ConfigurationError(message=f"{SHARDING_OFF_CONTRADICTION} on one level")
