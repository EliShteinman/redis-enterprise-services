# The field docstrings below are the field descriptions in the OpenAPI contract.
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.planning.spec.database_tree import DatabaseTree
from redis_enterprise_services.update.requests.update_database_permissions_request import UpdateDatabaseTarget


class UpdateDatabasePasswordRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    target: UpdateDatabaseTarget
    """Where the database is."""

    database: DatabaseTree
    """The database and every user permission, as the last result reported them. The update refuses when
    the cluster no longer holds exactly these objects."""

    password: str = Field(repr=False, examples=["N3w-Default-Passw0rd"])
    """The new password of the default user. It replaces every password the default user has, at once.
    Open connections stay open. An operation that
    ends rolled_back put the old password back."""
