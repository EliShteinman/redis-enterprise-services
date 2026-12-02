from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, JsonValue


class NamedResource(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(hide_input_in_errors=True)

    uid: int
    name: str


class ClusterObject(NamedResource):
    fields: dict[str, JsonValue]


class CreatedResource(ClusterObject):
    action_uid: str | None


class ActionStarted(BaseModel):
    action_uid: str | None


class AclRule(BaseModel):
    acl: str


class UserRoles(BaseModel):
    role_uids: list[int]


class UserPassword(BaseModel):
    password: str = Field(repr=False)
