from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.consts.redis_rules import CRDB_COMPRESSION_MAX, CRDB_COMPRESSION_MIN

type CrdbCompression = Annotated[int, Field(ge=CRDB_COMPRESSION_MIN, le=CRDB_COMPRESSION_MAX)]


class CrdbValues(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    causal_consistency: bool | None = None
    encryption: bool | None = None
    compression: CrdbCompression | None = None
