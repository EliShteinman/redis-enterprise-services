from pydantic import BaseModel, ConfigDict, Field, JsonValue, SecretStr

from redis_enterprise_services.enums.cluster import ClusterType, Environment


class ClusterCredentials(BaseModel):
    model_config = ConfigDict(frozen=True)

    username: str = Field(min_length=1)
    password: SecretStr = Field(min_length=1)


class ConfiguredCluster(BaseModel):
    model_config = ConfigDict(frozen=True)

    fqdn: str
    environment: Environment
    network: str
    site: str
    type: ClusterType
    api_url: str
    credentials: ClusterCredentials
    default_user_password: SecretStr
    database_override_levels: list[dict[str, JsonValue]]
    active_active_database_override_levels: list[dict[str, JsonValue]] = []
    crdb_overrides: dict[str, JsonValue] = {}
