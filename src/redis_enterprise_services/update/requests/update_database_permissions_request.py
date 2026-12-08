from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.planning.spec.database_tree import DatabaseTree
from redis_enterprise_services.planning.spec.desired_user import UniqueDesiredUsers


class UpdateDatabaseTarget(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    cluster: str = Field(examples=["cluster-a.net-a"])
    """The FQDN of the cluster that holds the database: the cluster field of the last result."""


class UpdateDatabasePermissionsRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    target: UpdateDatabaseTarget
    """Where the database is."""

    database: DatabaseTree
    """The database and every user permission, as the last result reported them. The update refuses when
    the cluster no longer holds exactly these objects."""

    users: UniqueDesiredUsers
    """Every user the database should have when the update ends, each name once. A user of
    database.permissions that is not here is removed with its role and ACL; a name that is not in
    database.permissions is added. Empty removes every user."""
