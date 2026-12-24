from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.dtos.cluster.crdb_database_config import (
    CrdbDatabaseConfig,
)
from redis_enterprise_services.dtos.cluster.database_creation_body import DatabaseCreationBody
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.urls.url_format import BaseUrl, is_same_url


class CrdbInstanceCluster(BaseModel):
    url: BaseUrl


class CrdbInstance(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(hide_input_in_errors=True)

    id: int
    cluster: CrdbInstanceCluster
    db_uid: str | None = None
    compression: int | None = None
    db_config: DatabaseFields = DatabaseFields()


class NamedCrdb(BaseModel):
    name: str


class NamedCrdbList(BaseModel):
    crdbs: list[NamedCrdb]


class StartedCrdbTask(BaseModel):
    id: str


class Crdb(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(hide_input_in_errors=True)

    guid: str
    name: str
    default_db_config: CrdbDatabaseConfig
    instances: list[CrdbInstance]
    causal_consistency: bool | None = None
    encryption: bool | None = None
    featureset_version: int | None = None
    protocol_version: int | None = None

    def has_instance(self, *, instance_id: int) -> bool:
        return instance_id in {instance.id for instance in self.instances}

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
    db_config: DatabaseFields


class CrdbInstancesChange(BaseModel):
    instances: list[CrdbInstanceChange]


class CrdbCompressionChange(BaseModel):
    id: int
    compression: int


class CrdbSettingsChange(BaseModel):
    default_db_config: DatabaseFields | None = None
    causal_consistency: bool | None = None
    encryption: bool | None = None
    instances: list[CrdbCompressionChange] | None = None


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
    default_db_config: DatabaseCreationBody
    causal_consistency: bool
    encryption: bool
    instances: list[CrdbInstanceInfo]


class CrdbInstanceAddition(BaseModel):
    add_instances: list[CrdbInstanceInfo]


class InstancesToRemove(BaseModel):
    instances: list[int]
    force_remove: bool | None = None


class CrdbPurge(BaseModel):
    instances: list[int]


class CrdbInstanceRemoval(BaseModel):
    remove_instances: InstancesToRemove


def instances_change(*, values_by_instance: dict[int, DatabaseFields]) -> CrdbInstancesChange:
    return CrdbInstancesChange(
        instances=[
            CrdbInstanceChange(id=instance_id, db_config=values)
            for instance_id, values in values_by_instance.items()
        ]
    )
