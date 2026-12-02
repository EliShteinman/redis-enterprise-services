# The field docstrings below are the field descriptions in the OpenAPI contract.
from typing import ClassVar, Self

from pydantic import ConfigDict, Field, PositiveInt, field_validator, model_validator

from redis_enterprise_services.consts.redis_rules import SHARDS_COUNT_MAX
from redis_enterprise_services.models.database_values import DatabaseValues, DataPersistence
from redis_enterprise_services.resources.models import NamedSpec

PERSISTENCE_MODE_BY_FIELD: dict[str, DataPersistence] = {"aof_policy": "aof", "snapshot_policy": "snapshot"}

SHARDING_FIELD: str = "sharding"
SHARD_KEY_REGEX_FIELD: str = "shard_key_regex"
SHARDS_COUNT_FIELD: str = "shards_count"
SINGLE_SHARD: int = 1
SHARDING_OFF_CONTRADICTION: str = (
    "shard_key_regex and shards_count above 1 do not go together with sharding false"
)


class DatabaseOptions(DatabaseValues):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=False)

    @field_validator(SHARDS_COUNT_FIELD)
    @classmethod
    def reject_more_shards_than_redis_allows(cls, shards_count: int | None) -> int | None:
        if shards_count is not None and shards_count > SHARDS_COUNT_MAX:
            raise ValueError(f"shards_count is at most {SHARDS_COUNT_MAX}")
        return shards_count

    @model_validator(mode="after")
    def reject_sharding_settings_with_sharding_off(self) -> Self:
        if contradicts_sharding_off(
            sharding=self.sharding, shard_key_regex=self.shard_key_regex, shards_count=self.shards_count
        ):
            raise ValueError(SHARDING_OFF_CONTRADICTION)
        return self

    @model_validator(mode="after")
    def reject_persistence_settings_of_another_mode(self) -> Self:
        for field, mode in PERSISTENCE_MODE_BY_FIELD.items():
            if getattr(self, field) is not None and self.data_persistence != mode:
                raise ValueError(f"{field} is sent only together with data_persistence {mode}")
        return self


class NewDatabase(NamedSpec, DatabaseOptions):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    name: str = Field(examples=["orders"])
    """The database name. Letters, digits and '-' (not first or last), up to the configured length. A name
    that breaks these rules is refused at once with invalid_name. A name already taken on the cluster ends
    the operation as rejected with name_taken."""

    memory_size: PositiveInt = Field(examples=[1073741824])
    """The memory limit of the database, in bytes."""


def contradicts_sharding_off(*, sharding: object, shard_key_regex: object, shards_count: object) -> bool:
    return sharding is False and holds_sharding_only_values(
        shard_key_regex=shard_key_regex, shards_count=shards_count
    )


def holds_sharding_only_values(*, shard_key_regex: object, shards_count: object) -> bool:
    return bool(shard_key_regex) or (isinstance(shards_count, int) and shards_count > SINGLE_SHARD)
