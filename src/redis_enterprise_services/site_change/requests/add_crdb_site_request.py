from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.models.non_empty import NonEmptyStr
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.spec.desired_user import UniqueDesiredUsers


class AddCrdbSiteRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    crdb: CrdbTree
    """The CRDB and, per site, its local database and every user permission, as the last result reported
    them. The addition refuses when a cluster no longer holds exactly these objects or when any site does not
    answer. The first site sends the addition."""

    cluster: NonEmptyStr = Field(examples=["cluster-c.net-a"])
    """The FQDN of the cluster to add, as written in the service configuration. It must be on the network of
    the other sites and not a site already."""

    users: UniqueDesiredUsers
    """Every user the new site gets, each name once and each with a password. Each one gets its own role and
    ACL on the new site, limited to this database."""
