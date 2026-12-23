from operator import is_none
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, JsonValue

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


class ErrorField(BaseModel):
    model_config = ConfigDict(frozen=True, use_attribute_docstrings=True)

    field: str = Field(examples=["shards_count"])
    """The field, by its name in the request."""

    current: JsonValue = Field(examples=[4])
    """The value the cluster holds."""

    requested: JsonValue = Field(examples=[2])
    """The value the request asks for."""


class SiteValue(BaseModel):
    model_config = ConfigDict(frozen=True, use_attribute_docstrings=True)

    cluster_url: str = Field(examples=["https://cluster-a.net-a:9443"])
    """The cluster of the site."""

    value: JsonValue = Field(examples=["allkeys-lru"])
    """The value of the site: what its local database holds, or the compression stored for the site."""


class DivergedField(BaseModel):
    model_config = ConfigDict(frozen=True, use_attribute_docstrings=True)

    field: str = Field(examples=["eviction_policy"])
    """The field that does not hold one value everywhere."""

    stored: JsonValue = Field(examples=["noeviction"])
    """The one value stored in the Active-Active database itself; null when it stores no single value."""

    sites: list[SiteValue]
    """The value on every site, also on the sites that hold the stored one."""


class RedisEnterpriseServicesError(Exception):
    code: ClassVar[str] = "internal_error"

    def __init__(
        self,
        *,
        message: str,
        cluster: ClusterErrorDetails | None = None,
        resources: list[ErrorResource] | None = None,
        fields: list[ErrorField] | None = None,
        diverged_fields: list[DivergedField] | None = None,
    ) -> None:
        super().__init__(message)
        self.message: str = message
        self.cluster: ClusterErrorDetails | None = cluster
        self.resources: list[ErrorResource] | None = resources
        self.fields: list[ErrorField] | None = fields
        self.diverged_fields: list[DivergedField] | None = diverged_fields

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
