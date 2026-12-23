# The field docstrings below are the field descriptions in the OpenAPI contract.
from operator import is_none
from typing import ClassVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.enums.cluster import ClusterResourceKind


class RemainingResource(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    cluster_url: str = Field(examples=["https://cluster-a.net-a:9443"])
    """The cluster the resource is on."""

    resource_type: ClusterResourceKind = Field(examples=["crdb"])
    """crdb is the Active-Active database itself; after a creation it stands for its local databases on
    every site too; after a delete, each local database is its own database item. permissions are the
    role-to-ACL links of the database. After a permissions update, a user item can also be a user whose new
    password was not set, and an acl item an ACL whose new rule was not undone."""

    name: str = Field(examples=["orders"])
    """The resource name. For permissions and crdb: the database name."""

    uid: int | None = Field(examples=[None])
    """The resource uid on the cluster, or null when it is unknown whether it was created. For permissions:
    the database uid. Always null for crdb and for Active-Active permissions, which crdb_guid identifies
    instead."""

    crdb_guid: UUID | None = Field(
        default=None,
        exclude_if=is_none,
        examples=["d71cefce-4e31-41fd-b654-37cbb2f39a01"],
    )
    """Only for crdb and Active-Active permissions: the CRDB guid. For crdb, missing when it is unknown
    whether the CRDB was created. A crdb item and an Active-Active permissions item, which covers every
    site, are reported on the coordinator, the first site."""

    last_error: str | None = Field(examples=["cluster_unavailable: cluster client is down"])
    """The last error of the resource, as '<code>: <message>': of its undo when the undo failed, otherwise
    of its step. The code is one of the error.code values. Null when there was none."""
