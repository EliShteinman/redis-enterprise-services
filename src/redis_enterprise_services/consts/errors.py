from http import HTTPStatus

from redis_enterprise_services.enums.errors import ApiErrorCode, ErrorCode, ErrorKind, PublicErrorCode
from redis_enterprise_services.models.error_code_rule import ErrorCodeRule

LOCATION_SEPARATOR: str = "."
API_ERROR_CODE_BY_HTTP_STATUS: dict[int, ApiErrorCode] = {
    HTTPStatus.BAD_REQUEST: ApiErrorCode.VALIDATION_ERROR,
    HTTPStatus.NOT_FOUND: ApiErrorCode.NOT_FOUND,
    HTTPStatus.METHOD_NOT_ALLOWED: ApiErrorCode.METHOD_NOT_ALLOWED,
}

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
    PublicErrorCode.MIXED_NETWORKS: ErrorCodeRule(
        kind=ErrorKind.CUSTOMER_FIXABLE,
        http_status=HTTPStatus.UNPROCESSABLE_CONTENT,
        meaning="the sites of an Active-Active database are not all on one network",
    ),
    PublicErrorCode.DUPLICATE_SITES: ErrorCodeRule(
        kind=ErrorKind.CUSTOMER_FIXABLE,
        http_status=HTTPStatus.UNPROCESSABLE_CONTENT,
        meaning="two sites of an Active-Active database resolve to the same cluster",
    ),
    PublicErrorCode.RESOURCE_MISMATCH: ErrorCodeRule(
        kind=ErrorKind.NEEDS_INVESTIGATION,
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        meaning="an object of the request holds another name or kind on the cluster than the request says",
    ),
    PublicErrorCode.RESOURCE_MISSING: ErrorCodeRule(
        kind=ErrorKind.NEEDS_INVESTIGATION,
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        meaning="an object of the request is no longer on the cluster",
    ),
    PublicErrorCode.FOREIGN_RESOURCES: ErrorCodeRule(
        kind=ErrorKind.NEEDS_INVESTIGATION,
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        meaning="an object that is not in the request is attached to the database or to one of its objects",
    ),
    PublicErrorCode.CRDB_MEMBERS_MISMATCH: ErrorCodeRule(
        kind=ErrorKind.NEEDS_INVESTIGATION,
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        meaning="the Active-Active database has other sites or instances than the request says, or nothing "
        "confirms that the site to purge was removed from it",
    ),
    PublicErrorCode.LOCAL_DATABASE_MISSING: ErrorCodeRule(
        kind=ErrorKind.NEEDS_INVESTIGATION,
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        meaning="a site of the Active-Active database lost its local database, so a delete would hang",
    ),
    PublicErrorCode.SITES_DIVERGED: ErrorCodeRule(
        kind=ErrorKind.NEEDS_INVESTIGATION,
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        meaning="the sites of the Active-Active database do not all hold the settings it stores",
    ),
    PublicErrorCode.INVALID_CHANGE: ErrorCodeRule(
        kind=ErrorKind.CUSTOMER_FIXABLE,
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        meaning="a requested value cannot be reached from the value the cluster holds",
    ),
    PublicErrorCode.ALREADY_HELD: ErrorCodeRule(
        kind=ErrorKind.CUSTOMER_FIXABLE,
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        meaning="a requested value is already what the cluster holds",
    ),
    PublicErrorCode.RESOURCE_NOT_READY: ErrorCodeRule(
        kind=ErrorKind.KNOWN_FAILURE,
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        meaning="the database is not active on the cluster, so the change did not start",
    ),
    PublicErrorCode.SITE_STILL_ANSWERS: ErrorCodeRule(
        kind=ErrorKind.KNOWN_FAILURE,
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        meaning="the site to remove by force answers, even if with an error",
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
    ApiErrorCode.UNAUTHENTICATED: ErrorCodeRule(
        kind=ErrorKind.KNOWN_FAILURE,
        http_status=HTTPStatus.UNAUTHORIZED,
        meaning="the credentials are missing or wrong",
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
INTERNAL_ERROR_MESSAGE: str = "internal error"
UNEXPECTED_ERROR_MESSAGE: str = "internal error: unexpected {error_type}"
VALIDATION_ERROR_MESSAGE: str = "the request does not match the contract"
UNAUTHENTICATED_MESSAGE: str = "the credentials are missing or wrong"
TRACEPARENT_ERROR_MESSAGE: str = "the traceparent header is not in the W3C format"
TRACE_ID_ERROR_MESSAGE: str = "the trace_id is not 32 lowercase hex characters, or it is all zeros"
UNNAMED_CLUSTER_MESSAGE: str = "an unnamed cluster"
