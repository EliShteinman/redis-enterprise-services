from collections.abc import Iterable
from http import HTTPStatus
from typing import ClassVar, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.enums.errors import ApiErrorCode, ErrorCode, ErrorKind, PublicErrorCode


class ErrorCodeRule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: ErrorKind
    http_status: HTTPStatus
    shows_cluster_details: bool = False
    meaning: str


DEFAULT_KINDS: dict[ErrorKind, str] = {
    ErrorKind.CUSTOMER_FIXABLE: "the customer can understand and fix it alone",
    ErrorKind.KNOWN_FAILURE: "support knows the cause from the code",
    ErrorKind.NEEDS_INVESTIGATION: "someone has to follow the trace through the chain",
}
DEFAULT_CODES: dict[ErrorCode, ErrorCodeRule] = {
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
        meaning="the Active-Active database has other sites or instances than the request says",
    ),
    PublicErrorCode.LOCAL_DATABASE_MISSING: ErrorCodeRule(
        kind=ErrorKind.NEEDS_INVESTIGATION,
        http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        meaning="a site of the Active-Active database lost its local database, so a delete would hang",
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
DEFAULT_PUBLIC_CODE_BY_INTERNAL_CODE: dict[str, ErrorCode] = {
    "resources_locked": PublicErrorCode.RESOURCES_LOCKED,
    "no_matching_cluster": PublicErrorCode.NO_MATCHING_CLUSTER,
    "mixed_networks": PublicErrorCode.MIXED_NETWORKS,
    "duplicate_sites": PublicErrorCode.DUPLICATE_SITES,
    "resource_mismatch": PublicErrorCode.RESOURCE_MISMATCH,
    "resource_missing": PublicErrorCode.RESOURCE_MISSING,
    "foreign_resources": PublicErrorCode.FOREIGN_RESOURCES,
    "crdb_members_mismatch": PublicErrorCode.CRDB_MEMBERS_MISMATCH,
    "local_database_missing": PublicErrorCode.LOCAL_DATABASE_MISSING,
    "invalid_name": PublicErrorCode.INVALID_NAME,
    "name_taken": PublicErrorCode.NAME_TAKEN,
    "invalid_request_value": ApiErrorCode.VALIDATION_ERROR,
    "operation_not_found": ApiErrorCode.OPERATION_NOT_FOUND,
    "configuration_error": PublicErrorCode.CONFIGURATION_ERROR,
    "cluster_rejected_request": PublicErrorCode.CLUSTER_REQUEST_FAILED,
    "database_creation_failed": PublicErrorCode.CLUSTER_REQUEST_FAILED,
    "cluster_action_failed": PublicErrorCode.CLUSTER_REQUEST_FAILED,
    "incomplete_cluster_object": PublicErrorCode.CLUSTER_REQUEST_FAILED,
    "database_activation_timeout": PublicErrorCode.CLUSTER_TIMEOUT,
    "database_deletion_timeout": PublicErrorCode.CLUSTER_TIMEOUT,
    "cluster_action_timeout": PublicErrorCode.CLUSTER_TIMEOUT,
    "crdb_task_failed": PublicErrorCode.CLUSTER_REQUEST_FAILED,
    "crdb_task_timeout": PublicErrorCode.CLUSTER_TIMEOUT,
    "crdb_task_read_refused": PublicErrorCode.CLUSTER_REQUEST_FAILED,
    "crdb_task_unanswered": PublicErrorCode.CLUSTER_UNAVAILABLE,
    "unreadable_cluster_response": PublicErrorCode.CLUSTER_UNAVAILABLE,
    "edge_unanswered": PublicErrorCode.CLUSTER_UNAVAILABLE,
    "edge_unreachable": PublicErrorCode.CLUSTER_UNAVAILABLE,
    "edge_connection_failed": PublicErrorCode.CLUSTER_UNAVAILABLE,
    "edge_outcome_unknown": PublicErrorCode.CLUSTER_UNAVAILABLE,
    "edge_rejected_response": PublicErrorCode.CLUSTER_UNAVAILABLE,
}


class ErrorMessages(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    internal: str = "internal error"
    unexpected: str = "internal error: unexpected {error_type}"
    validation: str = "the request does not match the contract"
    traceparent: str = "the traceparent header is not in the W3C format"
    trace_id: str = "the trace_id is not 32 lowercase hex characters, or it is all zeros"
    unnamed_cluster: str = "an unnamed cluster"


class ErrorDescriptions(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    public_code: str = "What kind of failure: {meanings}."
    public_kind: str = (
        "What to do with it: {kinds}. Every requires_manual_intervention is needs_investigation. "
        "A kind added later should be read as needs_investigation."
    )
    rejection_code: str = "What kind of failure: {meanings}."
    rejection_kind: str = (
        "What to do with it: {kinds}. A kind added later should be read as needs_investigation."
    )
    route_rejections: dict[str, dict[int, str]] = Field(
        default_factory=lambda: {
            "/v1/databases/create": {
                422: (
                    "The request does not match the contract or the traceparent header is missing or "
                    "malformed (validation_error), a name breaks the naming rules (invalid_name), or the "
                    "target has no configured cluster (no_matching_cluster)."
                ),
                500: (
                    "configuration_error (the service configuration cannot serve the request, and the "
                    "message says what in the configuration is wrong or missing) or internal_error (a "
                    "fixed message; the details are in the service log, by trace_id)."
                ),
            },
            "/v1/crdbs/create": {
                422: (
                    "The request does not match the contract or the traceparent header is missing or "
                    "malformed (validation_error), a name breaks the naming rules (invalid_name), a site "
                    "has no configured cluster (no_matching_cluster), the sites are on more than one "
                    "network (mixed_networks), or two of them resolve to the same cluster "
                    "(duplicate_sites)."
                ),
                500: (
                    "configuration_error (the service configuration cannot serve the request, and the "
                    "message says what in the configuration is wrong or missing; when it names fields "
                    "whose defaults differ between the sites, usually because the request mixes "
                    "environments, sending those fields in the request avoids it) or internal_error (a "
                    "fixed message; the details are in the service log, by trace_id)."
                ),
            },
            "/v1/databases/delete": {
                422: (
                    "The request does not match the contract or the traceparent header is missing or "
                    "malformed (validation_error), or no configured cluster has the FQDN of "
                    "target.cluster (no_matching_cluster)."
                ),
                500: (
                    "configuration_error (the service configuration cannot serve the request, and the "
                    "message says what in the configuration is wrong or missing) or internal_error (a "
                    "fixed message; the details are in the service log, by trace_id)."
                ),
            },
            "/v1/crdbs/delete": {
                422: (
                    "The request does not match the contract or the traceparent header is missing or "
                    "malformed (validation_error), no configured cluster has the FQDN of a site's cluster "
                    "(no_matching_cluster), or two sites name the same cluster (duplicate_sites)."
                ),
                500: (
                    "configuration_error (the service configuration cannot serve the request, and the "
                    "message says what in the configuration is wrong or missing) or internal_error (a "
                    "fixed message; the details are in the service log, by trace_id)."
                ),
            },
            "/v1/databases/permissions/update": {
                422: (
                    "The request does not match the contract or the traceparent header is missing or "
                    "malformed (validation_error; also an added user without a password, a password outside "
                    "redis_rules.password_min_length..password_max_length, or an acl_rule outside Redis's "
                    "ACL syntax), the name of an added user or the ACL or role name built from it breaks "
                    "the naming rules (invalid_name), or no configured cluster has the FQDN of "
                    "target.cluster (no_matching_cluster)."
                ),
                500: (
                    "configuration_error (the service configuration cannot serve the request, and the "
                    "message says what in the configuration is wrong or missing) or internal_error (a "
                    "fixed message; the details are in the service log, by trace_id)."
                ),
            },
            "/v1/crdbs/permissions/update": {
                422: (
                    "The request does not match the contract or the traceparent header is missing or "
                    "malformed (validation_error; also a user added on any site without a password, a "
                    "password outside redis_rules.password_min_length..password_max_length, or an acl_rule "
                    "outside Redis's ACL syntax), the name of an added user or the ACL or role name built "
                    "from it breaks the naming rules (invalid_name), no configured cluster has the FQDN of "
                    "a site's cluster (no_matching_cluster), or two sites name the same cluster "
                    "(duplicate_sites)."
                ),
                500: (
                    "configuration_error (the service configuration cannot serve the request, and the "
                    "message says what in the configuration is wrong or missing) or internal_error (a "
                    "fixed message; the details are in the service log, by trace_id)."
                ),
            },
            "/v1/operations/{trace_id}": {
                404: "The trace_id is not known, or its result has expired (operation_not_found).",
                422: (
                    "The traceparent header is missing or malformed, or the trace_id is not 32 lowercase "
                    "hex characters, or it is all zeros (validation_error)."
                ),
                500: "internal_error (a fixed message; the details are in the service log, by trace_id).",
            },
        }
    )


class ErrorSettings(TopicSettings):
    section: ClassVar[str] = "errors"
    model_config = topic_config(section=section)

    kinds: dict[ErrorKind, str] = Field(default_factory=lambda: dict(DEFAULT_KINDS))
    codes: dict[ErrorCode, ErrorCodeRule] = Field(default_factory=lambda: dict(DEFAULT_CODES))
    public_code_by_internal_code: dict[str, ErrorCode] = Field(
        default_factory=lambda: dict(DEFAULT_PUBLIC_CODE_BY_INTERNAL_CODE)
    )
    messages: ErrorMessages = Field(default_factory=ErrorMessages)
    descriptions: ErrorDescriptions = Field(default_factory=ErrorDescriptions)

    @model_validator(mode="after")
    def reject_a_code_or_kind_without_a_meaning(self) -> Self:
        missing: set[ErrorCode | ErrorKind] = ({*PublicErrorCode, *ApiErrorCode} - set(self.codes)) | (
            set(ErrorKind) - set(self.kinds)
        )
        if missing:
            raise ValueError(f"errors has no entry for {sorted(missing)}")
        return self

    def public_code_of(self, *, internal_code: str) -> ErrorCode:
        return self.public_code_by_internal_code.get(internal_code, PublicErrorCode.INTERNAL_ERROR)

    def rule_of(self, *, code: ErrorCode) -> ErrorCodeRule:
        return self.codes[code]

    def meanings_description(self, *, codes: Iterable[ErrorCode]) -> str:
        return ", ".join(f"{code} ({self.codes[code].meaning})" for code in codes)

    def kinds_description(self) -> str:
        return ", ".join(f"{kind} ({meaning})" for kind, meaning in self.kinds.items())
