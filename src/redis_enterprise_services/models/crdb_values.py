from operator import is_not_none

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.consts.redis_rules import CRDB_COMPRESSION_MAX, CRDB_COMPRESSION_MIN


class CrdbValues(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    causal_consistency: bool | None = None
    encryption: bool | None = None
    compression: int | None = Field(default=None, ge=CRDB_COMPRESSION_MIN, le=CRDB_COMPRESSION_MAX)

    def filled_field_names(self) -> list[str]:
        return [name for name, value in self if is_not_none(value)]

    def with_only_fields(self, *, names: list[str]) -> CrdbValues:
        return CrdbValues.model_validate(obj=self.model_dump(include=set(names)))

    def overridden_by(self, *, other: CrdbValues) -> CrdbValues:
        return CrdbValues.model_validate(obj=self.model_dump() | other.model_dump(exclude_none=True))
