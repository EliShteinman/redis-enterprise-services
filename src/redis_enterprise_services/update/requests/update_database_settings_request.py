# The field docstrings below are the field descriptions in the OpenAPI contract.
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.planning.spec.database_changes import DatabaseChanges
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree
from redis_enterprise_services.update.requests.update_database_permissions_request import UpdateDatabaseTarget


class UpdateDatabaseSettingsRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    target: UpdateDatabaseTarget
    """Where the database is."""

    database: DatabaseTree
    """The database and every user permission, as the last result reported them. The update refuses when
    the cluster no longer holds exactly these objects."""

    changes: DatabaseChanges
    """Only the settings that change, each with its new value. A field not sent keeps its value on the
    cluster. name, version, sharding and shard_key_regex are not edited here."""
