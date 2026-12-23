from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.models.non_empty import NonEmptyStr
from redis_enterprise_services.planning.spec.database_tree import CrdbTree


class ForceRemoveCrdbSiteRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    crdb: CrdbTree
    """The CRDB and, per site, its local database and every user permission, as the last result reported
    them, with the site that does not answer too. Every other site must answer and hold exactly these
    objects."""

    cluster: NonEmptyStr = Field(examples=["cluster-b.net-a"])
    """The FQDN of the site that does not answer, as written in the service configuration. It must be a site
    of crdb and not its only site. When it answers, even with an error, the request is refused
    (site_still_answers). POST /v1/crdbs/sites/remove removes a healthy site."""
