# The field docstrings below are the field descriptions in the OpenAPI contract.
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.planning.placement import SitePlacement
from redis_enterprise_services.planning.spec.database_spec import ActiveActiveSpec


class CreateCrdbTarget(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    sites: list[SitePlacement] = Field(min_length=1)
    """Where the Active-Active database is created: the site of one cluster per instance, all on one
    network. The first site coordinates the creation; one site gives a CRDB with a single instance."""


class CreateCrdbRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    target: CreateCrdbTarget
    """Where to create the Active-Active database."""

    spec: ActiveActiveSpec
    """What to create: the database, its users and the settings of the CRDB itself."""
