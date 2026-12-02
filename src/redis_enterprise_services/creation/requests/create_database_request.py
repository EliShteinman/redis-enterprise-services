# The field docstrings below are the field descriptions in the OpenAPI contract.
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.planning.placement import SitePlacement
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec


class CreateDatabaseTarget(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    site: SitePlacement
    """Where the database is created: the site of one cluster."""


class CreateDatabaseRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    target: CreateDatabaseTarget
    """Where to create the database."""

    spec: DatabaseSpec
    """What to create: the database and its users."""
