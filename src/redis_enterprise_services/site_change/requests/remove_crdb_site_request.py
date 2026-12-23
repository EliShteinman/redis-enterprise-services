from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.models.non_empty import NonEmptyStr
from redis_enterprise_services.planning.spec.database_tree import CrdbTree


class RemoveCrdbSiteRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    crdb: CrdbTree
    """The CRDB and, per site, its local database and every user permission, as the last result reported
    them. The removal refuses when a cluster no longer holds exactly these objects or when any site does not
    answer. The first remaining site sends the removal."""

    cluster: NonEmptyStr = Field(examples=["cluster-b.net-a"])
    """The FQDN of the site to remove, as written in the service configuration. It must be a site of crdb and
    not its only site: removing the last site deletes the whole CRDB, which is POST /v1/crdbs/delete."""
