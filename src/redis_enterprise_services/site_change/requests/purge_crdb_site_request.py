from typing import ClassVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.models.non_empty import NonEmptyStr
from redis_enterprise_services.planning.spec.database_tree import SiteTree


class PurgeCrdbSiteRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    crdb_guid: UUID
    """The guid of the CRDB the site was removed from by force."""

    name: NonEmptyStr = Field(examples=["orders"])
    """The database name."""

    site: SiteTree
    """The removed site: detached_site of the forced removal's result, as is. The service asks every other
    member the site still lists. It refuses when one of them does not answer (cluster_unavailable), when one
    still lists the site, or when none of them has the CRDB any more (crdb_members_mismatch).
    Data written only on this site is deleted for good."""
