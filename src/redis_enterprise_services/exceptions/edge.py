from typing import ClassVar

from redis_enterprise_services.contract.error_codes import ErrorCode
from redis_enterprise_services.enums.errors import PublicErrorCode
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError


class EdgeRejectedRequestError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "edge_rejected_request"


class EdgeUnansweredError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "edge_unanswered"
    public_code: ClassVar[ErrorCode] = PublicErrorCode.CLUSTER_UNAVAILABLE


class EdgeUnreachableError(EdgeUnansweredError):
    code: ClassVar[str] = "edge_unreachable"


class EdgeConnectionFailedError(EdgeUnansweredError):
    code: ClassVar[str] = "edge_connection_failed"


class EdgeOutcomeUnknownError(EdgeUnansweredError):
    code: ClassVar[str] = "edge_outcome_unknown"


class EdgeRejectedResponseError(EdgeUnansweredError):
    code: ClassVar[str] = "edge_rejected_response"

    def __init__(self, *, message: str, cluster_status_code: int | None) -> None:
        super().__init__(message=message)
        self.cluster_status_code: int | None = cluster_status_code
