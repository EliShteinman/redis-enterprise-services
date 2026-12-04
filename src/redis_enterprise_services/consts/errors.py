from http import HTTPStatus

from redis_enterprise_services.enums.errors import ApiErrorCode, ErrorCode, ErrorKind, PublicErrorCode
from redis_enterprise_services.exceptions.cluster import (
    ClusterActionFailedError,
    ClusterActionTimeoutError,
    ClusterRejectedRequestError,
    DatabaseActivationTimeoutError,
    DatabaseCreationFailedError,
    DatabaseDeletionTimeoutError,
    IncompleteClusterObjectError,
    UnreadableClusterResponseError,
    ValuesNotHeldError,
)
from redis_enterprise_services.exceptions.cluster_client import (
    ClusterClientConnectionFailedError,
    ClusterClientOutcomeUnknownError,
    ClusterClientRejectedResponseError,
    ClusterClientUnansweredError,
    ClusterClientUnreachableError,
)
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.exceptions.operation import OperationNotFoundError
from redis_enterprise_services.exceptions.planning import (
    InvalidNameError,
    InvalidRequestValueError,
    NameTakenError,
    NoMatchingClusterError,
)
from redis_enterprise_services.exceptions.saga import ResourcesLockedError
from redis_enterprise_services.models.error_code_rule import ErrorCodeRule

ERROR_KIND_MEANINGS: dict[ErrorKind, str] = {
    ErrorKind.CUSTOMER_FIXABLE: "the customer can understand and fix it alone",
    ErrorKind.KNOWN_FAILURE: "support knows the cause from the code",
    ErrorKind.NEEDS_INVESTIGATION: "someone has to follow the trace through the chain",
}
ERROR_CODE_RULES: dict[ErrorCode, ErrorCodeRule] = {
    PublicErrorCode.NAME_TAKEN: ErrorCodeRule(
        kind=ErrorKind.CUSTOMER_FIXABLE,
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        meaning="a name is taken on the cluster",
    ),
    PublicErrorCode.RESOURCES_LOCKED: ErrorCodeRule(
        kind=ErrorKind.KNOWN_FAILURE,
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        meaning="another operation holds the database or one of its users",
    ),
    PublicErrorCode.INVALID_NAME: ErrorCodeRule(
        kind=ErrorKind.CUSTOMER_FIXABLE,
        http_status=HTTPStatus.UNPROCESSABLE_CONTENT,
        meaning="a name breaks the naming rules",
    ),
    PublicErrorCode.NO_MATCHING_CLUSTER: ErrorCodeRule(
        kind=ErrorKind.CUSTOMER_FIXABLE,
        http_status=HTTPStatus.UNPROCESSABLE_CONTENT,
        meaning="no configured cluster for the target",
    ),
    PublicErrorCode.CLUSTER_UNAVAILABLE: ErrorCodeRule(
        kind=ErrorKind.KNOWN_FAILURE,
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        shows_cluster_details=True,
        meaning="the cluster or the cluster client cannot be reached",
    ),
    PublicErrorCode.CLUSTER_REQUEST_FAILED: ErrorCodeRule(
        kind=ErrorKind.KNOWN_FAILURE,
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        shows_cluster_details=True,
        meaning="the cluster refused or failed a request",
    ),
    PublicErrorCode.CLUSTER_TIMEOUT: ErrorCodeRule(
        kind=ErrorKind.KNOWN_FAILURE,
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        shows_cluster_details=True,
        meaning="the cluster did not finish in time",
    ),
    PublicErrorCode.CONFIGURATION_ERROR: ErrorCodeRule(
        kind=ErrorKind.KNOWN_FAILURE,
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        meaning="the service configuration cannot serve the request",
    ),
    PublicErrorCode.INTERNAL_ERROR: ErrorCodeRule(
        kind=ErrorKind.NEEDS_INVESTIGATION,
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        meaning="an unexpected failure inside the service, such as a bug or the service stopping",
    ),
    ApiErrorCode.VALIDATION_ERROR: ErrorCodeRule(
        kind=ErrorKind.CUSTOMER_FIXABLE,
        http_status=HTTPStatus.UNPROCESSABLE_CONTENT,
        meaning="the request does not match",
    ),
    ApiErrorCode.NOT_FOUND: ErrorCodeRule(
        kind=ErrorKind.NEEDS_INVESTIGATION, http_status=HTTPStatus.NOT_FOUND, meaning="unknown path"
    ),
    ApiErrorCode.OPERATION_NOT_FOUND: ErrorCodeRule(
        kind=ErrorKind.KNOWN_FAILURE, http_status=HTTPStatus.NOT_FOUND, meaning="unknown or expired trace id"
    ),
    ApiErrorCode.METHOD_NOT_ALLOWED: ErrorCodeRule(
        kind=ErrorKind.NEEDS_INVESTIGATION,
        http_status=HTTPStatus.METHOD_NOT_ALLOWED,
        meaning="the path does not take this method",
    ),
    ApiErrorCode.HTTP_ERROR: ErrorCodeRule(
        kind=ErrorKind.NEEDS_INVESTIGATION,
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        meaning="another HTTP error, with its own status",
    ),
}
PUBLIC_CODE_BY_INTERNAL_CODE: dict[str, ErrorCode] = {
    ResourcesLockedError.code: PublicErrorCode.RESOURCES_LOCKED,
    NoMatchingClusterError.code: PublicErrorCode.NO_MATCHING_CLUSTER,
    InvalidNameError.code: PublicErrorCode.INVALID_NAME,
    NameTakenError.code: PublicErrorCode.NAME_TAKEN,
    InvalidRequestValueError.code: ApiErrorCode.VALIDATION_ERROR,
    OperationNotFoundError.code: ApiErrorCode.OPERATION_NOT_FOUND,
    ConfigurationError.code: PublicErrorCode.CONFIGURATION_ERROR,
    ClusterRejectedRequestError.code: PublicErrorCode.CLUSTER_REQUEST_FAILED,
    DatabaseCreationFailedError.code: PublicErrorCode.CLUSTER_REQUEST_FAILED,
    ClusterActionFailedError.code: PublicErrorCode.CLUSTER_REQUEST_FAILED,
    IncompleteClusterObjectError.code: PublicErrorCode.CLUSTER_REQUEST_FAILED,
    ValuesNotHeldError.code: PublicErrorCode.CLUSTER_REQUEST_FAILED,
    DatabaseActivationTimeoutError.code: PublicErrorCode.CLUSTER_TIMEOUT,
    DatabaseDeletionTimeoutError.code: PublicErrorCode.CLUSTER_TIMEOUT,
    ClusterActionTimeoutError.code: PublicErrorCode.CLUSTER_TIMEOUT,
    UnreadableClusterResponseError.code: PublicErrorCode.CLUSTER_UNAVAILABLE,
    ClusterClientUnansweredError.code: PublicErrorCode.CLUSTER_UNAVAILABLE,
    ClusterClientUnreachableError.code: PublicErrorCode.CLUSTER_UNAVAILABLE,
    ClusterClientConnectionFailedError.code: PublicErrorCode.CLUSTER_UNAVAILABLE,
    ClusterClientOutcomeUnknownError.code: PublicErrorCode.CLUSTER_UNAVAILABLE,
    ClusterClientRejectedResponseError.code: PublicErrorCode.CLUSTER_UNAVAILABLE,
}
INTERNAL_ERROR_MESSAGE: str = "internal error"
UNEXPECTED_ERROR_MESSAGE: str = "internal error: unexpected {error_type}"
