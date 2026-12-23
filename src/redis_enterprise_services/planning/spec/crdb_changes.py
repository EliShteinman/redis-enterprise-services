# The field docstrings below are the field descriptions in the OpenAPI contract.
from typing import ClassVar

from pydantic import ConfigDict, Field

from redis_enterprise_services.consts.redis_rules import (
    CRDB_COMPRESSION_MAX,
    CRDB_COMPRESSION_MIN,
    SHARDS_COUNT_MAX,
)
from redis_enterprise_services.models.crdb_values import CrdbValues
from redis_enterprise_services.planning.spec.database_changes import DatabaseChanges


class CrdbChanges(DatabaseChanges):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    shards_count: int | None = Field(default=None, ge=1, le=SHARDS_COUNT_MAX, examples=[4])
    """The new number of primary shards on every site, up to the configured limit: a multiple of the current
    count, above it. Refused on an Active-Active database created without sharding. It cannot be undone, so
    it changes last, after every other field."""

    causal_consistency: bool | None = Field(default=None, examples=[True])
    """Whether the Active-Active database keeps causal consistency between its sites."""

    encryption: bool | None = Field(default=None, examples=[True])
    """Whether the traffic between the sites is encrypted."""

    compression: int | None = Field(
        default=None, ge=CRDB_COMPRESSION_MIN, le=CRDB_COMPRESSION_MAX, examples=[6]
    )
    """The compression level of the traffic between the sites, from 0 (none) to 6 (highest), one value for
    every site."""

    @property
    def crdb_values(self) -> CrdbValues:
        return CrdbValues.model_validate(obj=self.model_dump(include=set(CrdbValues.model_fields)))
