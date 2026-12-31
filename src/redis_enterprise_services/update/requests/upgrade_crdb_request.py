# The field docstrings below are the field descriptions in the OpenAPI contract.
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.models.redis_version import RedisVersion
from redis_enterprise_services.planning.spec.database_tree import CrdbTree


class UpgradeCrdbRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    crdb: CrdbTree
    """The CRDB and, per site, its local database and every user permission, as the last result reported
    them. The upgrade refuses when a cluster no longer holds exactly these objects, or when any site does
    not answer."""

    version: RedisVersion = Field(examples=["8.6"])
    """The Redis version to upgrade every site to, as major.minor. No site may be above it, at least one has
    to be below it, and every cluster has to support it. An upgrade cannot be undone."""
