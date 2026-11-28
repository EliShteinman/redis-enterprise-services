from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.enums.operation import ResourceType


class ClusterErrorDetails(BaseModel):
    model_config = ConfigDict(frozen=True)

    url: str | None = None
    error_code: str | None = None


class ErrorResource(BaseModel):
    model_config = ConfigDict(frozen=True)

    cluster_url: str = Field(
        description="The cluster the object is on.", examples=["https://cluster-a.net-a:9443"]
    )
    resource_type: ResourceType = Field(description="What kind of object it is.", examples=["role"])
    uid: int | None = Field(default=None, description="The object's uid on the cluster.", examples=[4])
    name: str | None = Field(
        default=None,
        description="The object's name on the cluster, when it was read.",
        examples=["orders-app-role"],
    )
    crdb_guid: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Only for a crdb: its guid, since a crdb has no uid.",
        examples=["d71cefce-4e31-41fd-b654-37cbb2f39a01"],
    )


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


def with_cluster_url[TError: RedisEnterpriseServicesError](*, error: TError, cluster_url: str) -> TError:
    if error.cluster is None or error.cluster.url is None:
        error.cluster = (error.cluster or ClusterErrorDetails()).model_copy(update={"url": cluster_url})
    return error
