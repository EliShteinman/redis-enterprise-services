from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.enums.cluster import RoleManagement


class NamedSpec(BaseModel):
    name: str


class NewAcl(NamedSpec):
    acl: str = Field(min_length=1)


class NewUser(NamedSpec):
    password: str = Field(min_length=1)
    role_uids: list[int] = Field(min_length=1)


class NewRole(NamedSpec):
    management: RoleManagement
    database_uids: list[int] = Field(min_length=1)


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


class UpdateStarted(BaseModel):
    action_uid: str | None


class AclRule(BaseModel):
    acl: str


class UserPassword(BaseModel):
    password: str = Field(repr=False)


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
