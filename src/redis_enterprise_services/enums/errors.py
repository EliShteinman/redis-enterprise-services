from enum import StrEnum


class PublicErrorCode(StrEnum):
    NAME_TAKEN = "name_taken"
    RESOURCES_LOCKED = "resources_locked"
    INVALID_NAME = "invalid_name"
    NO_MATCHING_CLUSTER = "no_matching_cluster"
    MIXED_NETWORKS = "mixed_networks"
    DUPLICATE_SITES = "duplicate_sites"
    RESOURCE_MISMATCH = "resource_mismatch"
    RESOURCE_MISSING = "resource_missing"
    FOREIGN_RESOURCES = "foreign_resources"
    CRDB_MEMBERS_MISMATCH = "crdb_members_mismatch"
    LOCAL_DATABASE_MISSING = "local_database_missing"
    SITES_DIVERGED = "sites_diverged"
    INVALID_CHANGE = "invalid_change"
    ALREADY_HELD = "already_held"
    RESOURCE_NOT_READY = "resource_not_ready"
    SITE_STILL_ANSWERS = "site_still_answers"
    CLUSTER_UNAVAILABLE = "cluster_unavailable"
    CLUSTER_REQUEST_FAILED = "cluster_request_failed"
    CLUSTER_TIMEOUT = "cluster_timeout"
    CONFIGURATION_ERROR = "configuration_error"
    INTERNAL_ERROR = "internal_error"


class ApiErrorCode(StrEnum):
    VALIDATION_ERROR = "validation_error"
    UNAUTHENTICATED = "unauthenticated"
    NOT_FOUND = "not_found"
    OPERATION_NOT_FOUND = "operation_not_found"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    HTTP_ERROR = "http_error"


class ErrorKind(StrEnum):
    CUSTOMER_FIXABLE = "customer_fixable"
    KNOWN_FAILURE = "known_failure"
    NEEDS_INVESTIGATION = "needs_investigation"


type ErrorCode = PublicErrorCode | ApiErrorCode


def operation_error_code(code: ErrorCode) -> PublicErrorCode:
    return code if isinstance(code, PublicErrorCode) else PublicErrorCode.INTERNAL_ERROR
