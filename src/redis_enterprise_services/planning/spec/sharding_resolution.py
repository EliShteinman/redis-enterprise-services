from operator import is_none

from redis_enterprise_services.databases.new_database import SINGLE_SHARD, holds_sharding_only_values
from redis_enterprise_services.models.database_values import DatabaseValues


def layered_database_values(*, layers: list[DatabaseValues]) -> DatabaseValues:
    values: DatabaseValues = DatabaseValues()
    for layer in layers:
        values = fitting_below(values=values, layer=layer).overridden_by(other=layer)
    return values


def fitting_below(*, values: DatabaseValues, layer: DatabaseValues) -> DatabaseValues:
    if layer.sharding is False:
        return without_sharding_only_values(values=values)
    if is_none(layer.sharding) and asks_for_sharding(values=layer):
        return without_sharding_off(values=values)
    return values


def without_sharding_off(*, values: DatabaseValues) -> DatabaseValues:
    return values if values.sharding else values.model_copy(update={"sharding": None})


def without_sharding_only_values(*, values: DatabaseValues) -> DatabaseValues:
    if holds_sharding_only_values(shard_key_regex=None, shards_count=values.shards_count):
        return values.model_copy(update={"shard_key_regex": None, "shards_count": None})
    return values.model_copy(update={"shard_key_regex": None})


def with_sharding_completed(*, values: DatabaseValues, sharding_values: DatabaseValues) -> DatabaseValues:
    if wants_sharding(values=values):
        return sharding_values.overridden_by(other=values).model_copy(update={"sharding": True})
    single_shard: DatabaseValues = DatabaseValues(shards_count=SINGLE_SHARD)
    return single_shard.overridden_by(other=values).model_copy(update={"sharding": False})


def wants_sharding(*, values: DatabaseValues) -> bool:
    return asks_for_sharding(values=values) if is_none(values.sharding) else bool(values.sharding)


def asks_for_sharding(*, values: DatabaseValues) -> bool:
    return holds_sharding_only_values(
        shard_key_regex=values.shard_key_regex, shards_count=values.shards_count
    )
