from typing import ClassVar

from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError


class ClusterClientRejectedRequestError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "cluster_client_rejected_request"


class ClusterClientUnansweredError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "cluster_client_unanswered"


class ClusterClientUnreachableError(ClusterClientUnansweredError):
    code: ClassVar[str] = "cluster_client_unreachable"


class ClusterClientConnectionFailedError(ClusterClientUnansweredError):
    code: ClassVar[str] = "cluster_client_connection_failed"


class ClusterClientOutcomeUnknownError(ClusterClientUnansweredError):
    code: ClassVar[str] = "cluster_client_outcome_unknown"


class ClusterClientTimeoutError(ClusterClientOutcomeUnknownError):
    code: ClassVar[str] = "cluster_client_timeout"


class ClusterClientRejectedResponseError(ClusterClientUnansweredError):
    code: ClassVar[str] = "cluster_client_rejected_response"

    def __init__(self, *, message: str, cluster_status_code: int | None) -> None:
        super().__init__(message=message)
        self.cluster_status_code: int | None = cluster_status_code
