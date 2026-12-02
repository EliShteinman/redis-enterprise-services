from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue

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


class RoleResourceScope(BaseModel):
    type: str
    uids: list[str]


class RoleCreationBody(BaseModel):
    name: str
    management: RoleManagement
    resources: list[RoleResourceScope]


class NamedResource(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(hide_input_in_errors=True)

    uid: int
    name: str


class ClusterObject(NamedResource):
    fields: dict[str, JsonValue]


class CreatedResource(ClusterObject):
    action_uid: str | None


class DeletionStarted(BaseModel):
    action_uid: str | None


class CreateResourceInput[TSpec: NamedSpec](BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    spec: TSpec
