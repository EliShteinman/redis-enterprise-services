from pydantic import BaseModel, Field

from redis_enterprise_services.dtos.cluster.crdb_database_config import CrdbDatabaseConfig


class CrdbInstanceSettings(BaseModel):
    cluster_url: str
    id: int
    compression: int


class CrdbConfigSnapshot(BaseModel):
    default_db_config: CrdbDatabaseConfig
    causal_consistency: bool
    encryption: bool
    featureset_version: int | None = None
    protocol_version: int | None = None
    instances: list[CrdbInstanceSettings] = Field(default_factory=list)
