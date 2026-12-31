from operator import is_none
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.enums.cluster import ClusterResourceKind


class ClusterErrorDetails(BaseModel):
    model_config = ConfigDict(frozen=True)

    url: str | None = None
    error_code: str | None = None


class ErrorResource(BaseModel):
    model_config = ConfigDict(frozen=True, use_attribute_docstrings=True)

    cluster_url: str = Field(examples=["https://cluster-a.net-a:9443"])
    """The cluster the object is on."""

    resource_type: ClusterResourceKind = Field(examples=["role"])
    """What kind of object it is."""

    uid: int | None = Field(default=None, examples=[4])
    """The object's uid on the cluster."""

    name: str | None = Field(default=None, examples=["orders-app-role"])
    """The object's name on the cluster, when it was read."""

    crdb_guid: str | None = Field(
        default=None,
        exclude_if=is_none,
        examples=["d71cefce-4e31-41fd-b654-37cbb2f39a01"],
    )
    """Only for a crdb: its guid, since a crdb has no uid."""


class RedisEnterpriseServicesError(Exception):
    code: ClassVar[str] = "internal_error"

    def __init__(
        self,
        *,
        message: str,
        cluster: ClusterErrorDetails | None = None,
        resources: list[ErrorResource] | None = None,
    ) -> None:
        super().__init__(message)
        self.message: str = message
        self.cluster: ClusterErrorDetails | None = cluster
        self.resources: list[ErrorResource] | None = resources

    def coded_message(self) -> str:
        return f"{self.code}: {self.message}"


def add_cluster_url_unless_known[TError: RedisEnterpriseServicesError](
    *, error: TError, cluster_url: str
) -> TError:
    if error.cluster and error.cluster.url:
        return error
    known_details: ClusterErrorDetails = error.cluster if error.cluster else ClusterErrorDetails()
    error.cluster = known_details.model_copy(update={"url": cluster_url})
    return error
