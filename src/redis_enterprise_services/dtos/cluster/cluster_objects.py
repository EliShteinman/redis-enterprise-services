from typing import Any

from pydantic import BaseModel


class NamedResource(BaseModel, frozen=True, hide_input_in_errors=True):
    uid: int
    name: str


class CreatedResource[TObject: NamedResource = Any](NamedResource, frozen=True):
    fields: TObject
    action_uid: str | None


class DeletionStarted(BaseModel):
    action_uid: str | None
