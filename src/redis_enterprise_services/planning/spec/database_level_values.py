from redis_enterprise_services.databases.new_database import (
    SHARDING_OFF_CONTRADICTION,
    contradicts_sharding_off,
)
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.models.database_values import DatabaseValues


def checked_level_values(*, level: DatabaseValues) -> DatabaseValues:
    if contradicts_sharding_off(
        sharding=level.sharding, shard_key_regex=level.shard_key_regex, shards_count=level.shards_count
    ):
        raise ConfigurationError(message=f"{SHARDING_OFF_CONTRADICTION} on one level")
    return level
