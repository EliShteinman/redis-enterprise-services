from typing import ClassVar
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from redis_enterprise_services.cluster.models import ClusterTarget
from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.urls.url_format import BaseUrl, is_same_url


class CrdbInstanceCluster(BaseModel):
    url: BaseUrl


class CrdbInstance(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(hide_input_in_errors=True)

    id: int
    cluster: CrdbInstanceCluster
    db_uid: str | None = None
    compression: int | None = None
    db_config: dict[str, JsonValue] = Field(default_factory=dict, repr=False)


class NamedCrdb(BaseModel):
    name: str


class Crdb(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(hide_input_in_errors=True)

    guid: str
    name: str
    default_db_config: dict[str, JsonValue] = Field(repr=False)
    instances: list[CrdbInstance]
    causal_consistency: bool | None = None
    encryption: bool | None = None
    featureset_version: int | None = None
    protocol_version: int | None = None

    def instance_on(self, *, api_url: str) -> CrdbInstance | None:
        return next(
            (
                instance
                for instance in self.instances
                if is_same_url(url=instance.cluster.url, other_url=api_url)
            ),
            None,
        )


class CrdbInstanceChange(BaseModel):
    id: int
    db_config: dict[str, JsonValue]


class CrdbInstancesChange(BaseModel):
    instances: list[CrdbInstanceChange]


class CrdbClusterCredentials(BaseModel):
    username: str
    password: str = Field(repr=False)


class CrdbClusterInfo(BaseModel):
    url: str
    name: str
    credentials: CrdbClusterCredentials


class CrdbInstanceInfo(BaseModel):
    cluster: CrdbClusterInfo
    compression: int


class CrdbCreationBody(BaseModel):
    name: str
    default_db_config: dict[str, JsonValue] = Field(repr=False)
    causal_consistency: bool
    encryption: bool
    instances: list[CrdbInstanceInfo]


def instances_change(*, values_by_instance: dict[int, dict[str, JsonValue]]) -> CrdbInstancesChange:
    return CrdbInstancesChange(
        instances=[
            CrdbInstanceChange(id=instance_id, db_config=values)
            for instance_id, values in values_by_instance.items()
        ]
    )


def crdb_creation_body(
    *,
    name: str,
    default_db_config: dict[str, JsonValue],
    members: list[ClusterTarget],
    settings: CrdbCreationSettings,
) -> CrdbCreationBody:
    return CrdbCreationBody(
        name=name,
        default_db_config=default_db_config,
        causal_consistency=settings.causal_consistency,
        encryption=settings.encryption,
        instances=[
            CrdbInstanceInfo(
                compression=settings.compression,
                cluster=CrdbClusterInfo(
                    url=member.api_url,
                    name=urlsplit(member.api_url).hostname or "",
                    credentials=CrdbClusterCredentials(
                        username=member.credentials.username,
                        password=member.credentials.password.get_secret_value(),
                    ),
                ),
            )
            for member in members
        ],
    )
