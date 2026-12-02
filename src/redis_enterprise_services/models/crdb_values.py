from pydantic import BaseModel, ConfigDict


class CrdbValues(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    causal_consistency: bool | None = None
    encryption: bool | None = None
    compression: int | None = None
