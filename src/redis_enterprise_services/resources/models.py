from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.enums.cluster import RoleManagement
from redis_enterprise_services.models.non_empty import NonEmptyList, NonEmptyStr


class NamedSpec(BaseModel):
    name: str


class NewAcl(NamedSpec):
    acl: NonEmptyStr


class NewUser(NamedSpec):
    password: NonEmptyStr
    role_uids: NonEmptyList[int]


class NewRole(NamedSpec):
    management: RoleManagement
    database_uids: NonEmptyList[int]


class DeleteResourceInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    uid: int
    name: str


class DeletedResource(BaseModel):
    uid: int
    name: str
    already_gone: bool


class CreateResourceInput[TSpec: NamedSpec](BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    spec: TSpec
