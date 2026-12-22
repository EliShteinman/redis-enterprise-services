from typing import Any

from pydantic import BaseModel, Field

from redis_enterprise_services.dtos.cluster.cluster_answer import ClusterAnswer, TextOrNone


class NamedResource(BaseModel, frozen=True, hide_input_in_errors=True):
    uid: int
    name: str


class CreatedResource[TObject: NamedResource = Any](NamedResource, frozen=True):
    fields: TObject
    action_uid: str | None


class ActionStarted(ClusterAnswer):
    action_uid: TextOrNone = None


class AclRule(BaseModel):
    acl: str


class UserPassword(BaseModel):
    password: str = Field(repr=False)
