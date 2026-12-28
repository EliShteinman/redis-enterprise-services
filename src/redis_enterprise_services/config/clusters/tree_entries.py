from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, JsonValue

from redis_enterprise_services.config.field_types import Port
from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.models.crdb_values import CrdbValues
from redis_enterprise_services.models.database_values import DatabaseValues
from redis_enterprise_services.models.non_empty import NonEmptyMap, NonEmptySecret, NonEmptyStr

type ClusterFqdn = Annotated[
    str, Field(pattern=r"^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?(:[1-9][0-9]{0,4})?$")
]


class LevelValues(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: NonEmptyStr | None = None
    password: NonEmptySecret | None = None
    default_user_password: NonEmptySecret | None = None
    api_port: Port | None = None
    database: DatabaseValues = DatabaseValues()


class ActiveActiveValues(BaseModel):
    model_config = ConfigDict(extra="forbid")

    database: DatabaseValues = DatabaseValues()
    crdb: CrdbValues = CrdbValues()


class EnvironmentOrNetworkValues(LevelValues):
    active_active: ActiveActiveValues = ActiveActiveValues()


class ClusterEntry(LevelValues):
    type: ClusterType = ClusterType.GENERIC


class SiteEntry(LevelValues):
    clusters: NonEmptyMap[ClusterFqdn, ClusterEntry]


class NetworkEntry(EnvironmentOrNetworkValues):
    sites: NonEmptyMap[str, SiteEntry]


class EnvironmentEntry(EnvironmentOrNetworkValues):
    networks: NonEmptyMap[str, NetworkEntry]


def upper_keys(tree: dict[str, JsonValue]) -> dict[str, JsonValue]:
    return {key.upper(): value for key, value in tree.items()}


type ClusterTree = Annotated[NonEmptyMap[Environment, EnvironmentEntry], BeforeValidator(upper_keys)]
