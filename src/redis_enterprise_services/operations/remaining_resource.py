# The field docstrings below are the field descriptions in the OpenAPI contract.
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.enums.cluster import ClusterResourceKind


class RemainingResource(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    cluster_url: str = Field(examples=["https://cluster-a.net-a:9443"])
    """The cluster the resource is on."""

    resource_type: ClusterResourceKind = Field(examples=["acl"])
    """permissions are the role-to-ACL links of the database."""

    name: str = Field(examples=["orders-app-acl"])
    """The resource name. For permissions: the database name."""

    uid: int | None = Field(examples=[11])
    """The resource uid on the cluster, or null when it is unknown whether it was created. For permissions:
    the database uid."""

    last_error: str | None = Field(examples=["cluster_unavailable: cluster client is down"])
    """The last error of the resource, as '<code>: <message>': of its undo when the undo failed, otherwise
    of its step. The code is one of the error.code values. Null when there was none."""
