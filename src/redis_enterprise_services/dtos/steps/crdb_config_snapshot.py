from pydantic import BaseModel, Field, JsonValue


class CrdbInstanceSettings(BaseModel):
    cluster_url: str
    id: int
    compression: int


class CrdbConfigSnapshot(BaseModel):
    default_db_config: dict[str, JsonValue]
    causal_consistency: bool
    encryption: bool
    featureset_version: int | None = None
    protocol_version: int | None = None
    instances: list[CrdbInstanceSettings] = Field(default_factory=list)
