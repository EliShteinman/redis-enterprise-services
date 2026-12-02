from pydantic import BaseModel, ConfigDict, SecretStr

from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.models.crdb_values import CrdbValues
from redis_enterprise_services.models.database_values import DatabaseValues
from redis_enterprise_services.models.non_empty import NonEmptySecret, NonEmptyStr


class ClusterCredentials(BaseModel):
    model_config = ConfigDict(frozen=True)

    username: NonEmptyStr
    password: NonEmptySecret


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
    database_override_levels: list[DatabaseValues]
    active_active_database_override_levels: list[DatabaseValues] = []
    crdb_overrides: CrdbValues = CrdbValues()
