# The field docstrings below are the field descriptions in the OpenAPI contract.
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.planning.spec.database_tree import CrdbTree


class UpdateCrdbPasswordRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    crdb: CrdbTree
    """The CRDB and, per site, its local database and every user permission, as the last result reported
    them. The update refuses when a cluster no longer holds exactly these objects, or when any site does
    not answer."""

    password: str = Field(repr=False, examples=["N3w-Default-Passw0rd"])
    """The new password of the default user, the same on every site. It replaces every password the default
    user has, at once. Open connections stay open. An operation that
    ends rolled_back put the old password back."""
