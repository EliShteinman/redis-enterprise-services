# The field docstrings below are the field descriptions in the OpenAPI contract.
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.models.redis_version import RedisVersion
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree
from redis_enterprise_services.update.requests.update_database_permissions_request import UpdateDatabaseTarget


class UpgradeDatabaseRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    target: UpdateDatabaseTarget
    """Where the database is."""

    database: DatabaseTree
    """The database and every user permission, as the last result reported them. The upgrade refuses when
    the cluster no longer holds exactly these objects."""

    version: RedisVersion = Field(examples=["8.6"])
    """The Redis version to upgrade to, as major.minor. It has to be above the current one, and the cluster
    has to support it. An upgrade cannot be undone."""
