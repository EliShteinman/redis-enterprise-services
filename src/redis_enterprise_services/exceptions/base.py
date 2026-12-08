from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class ClusterErrorDetails(BaseModel):
    model_config = ConfigDict(frozen=True)

    url: str | None = None
    error_code: str | None = None


class RedisEnterpriseServicesError(Exception):
    code: ClassVar[str] = "internal_error"

    def __init__(self, *, message: str, cluster: ClusterErrorDetails | None = None) -> None:
        super().__init__(message)
        self.message: str = message
        self.cluster: ClusterErrorDetails | None = cluster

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
