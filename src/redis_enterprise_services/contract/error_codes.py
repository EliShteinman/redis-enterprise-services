from http import HTTPStatus

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.enums.errors import ApiErrorCode, ErrorKind, PublicErrorCode

type ErrorCode = PublicErrorCode | ApiErrorCode


class ErrorCodeRule(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: ErrorKind
    http_status: HTTPStatus
    shows_cluster_details: bool = False
    meaning: str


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
        meaning="the cluster or the edge service cannot be reached",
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
        kind=ErrorKind.KNOWN_FAILURE,
        http_status=HTTPStatus.NOT_FOUND,
        meaning="unknown or expired trace id",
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
