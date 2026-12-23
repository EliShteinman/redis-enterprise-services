# The field docstrings below are the field descriptions in the OpenAPI contract.
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.planning.spec.crdb_changes import CrdbChanges
from redis_enterprise_services.planning.spec.database_tree import CrdbTree


class UpdateCrdbSettingsRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    crdb: CrdbTree
    """The CRDB and, per site, its local database and every user permission, as the last result reported
    them. The update refuses when a cluster no longer holds exactly these objects, when any site does not
    answer, or when the sites do not all hold the same settings."""

    changes: CrdbChanges
    """Only the settings that change, each with its new value, the same on every site. A field not sent keeps
    its value. name, version, sharding and shard_key_regex are not edited here."""
