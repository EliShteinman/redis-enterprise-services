from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.planning.spec.database_tree import DatabaseTree


class DeleteDatabaseTarget(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    cluster: str = Field(examples=["cluster-a.net-a"])
    """The FQDN of the cluster that holds the database: the cluster field of the last result."""


class DeleteDatabaseRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    target: DeleteDatabaseTarget
    """Where the database is."""

    database: DatabaseTree
    """The database and every user permission, as the last result (of the creation or of a permissions
    update) reported them. The delete removes exactly these objects, and refuses when the cluster holds
    anything else on them."""
