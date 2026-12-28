from redis_enterprise_services.consts.errors import (
    ERROR_CODE_RULES,
    INTERNAL_ERROR_MESSAGE,
    UNEXPECTED_ERROR_MESSAGE,
)
from redis_enterprise_services.enums.errors import (
    ApiErrorCode,
    ErrorCode,
    PublicErrorCode,
    operation_error_code,
)
from redis_enterprise_services.exceptions.base import (
    DivergedField,
    ErrorField,
    ErrorResource,
    RedisEnterpriseServicesError,
)
from redis_enterprise_services.exceptions.cluster import (
    ClusterActionFailedError,
    ClusterActionTimeoutError,
    ClusterRejectedRequestError,
    CrdbLeftoverUnknownError,
    CrdbTaskFailedError,
    CrdbTaskReadRefusedError,
    CrdbTaskTimeoutError,
    CrdbTaskUnansweredError,
    DatabaseActivationTimeoutError,
    DatabaseCreationFailedError,
    DatabaseDeletionTimeoutError,
    IncompleteClusterObjectError,
    SamePasswordUnconfirmedError,
    UnreadableClusterResponseError,
    UpdateUnconfirmedError,
    ValuesNotHeldError,
)
from redis_enterprise_services.exceptions.cluster_client import (
    ClusterClientConnectionFailedError,
    ClusterClientOutcomeUnknownError,
    ClusterClientRejectedResponseError,
    ClusterClientTimeoutError,
    ClusterClientUnansweredError,
    ClusterClientUnreachableError,
)
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.exceptions.operation import OperationNotFoundError
from redis_enterprise_services.exceptions.planning import (
    CrdbMembersMismatchError,
    DuplicateSitesError,
    ForeignResourcesError,
    InvalidChangeError,
    InvalidNameError,
    InvalidRequestValueError,
    LocalDatabaseMissingError,
    MixedNetworksError,
    NameTakenError,
    NoMatchingClusterError,
    ResourceMismatchError,
    ResourceMissingError,
    ResourceNotReadyError,
    SitesDivergedError,
    SiteStillAnswersError,
    ValueAlreadyHeldError,
)
from redis_enterprise_services.exceptions.saga import ResourcesLockedError
from redis_enterprise_services.models.error_code_rule import ErrorCodeRule
from redis_enterprise_services.operations.errors.public_error import PublicError

PUBLIC_CODE_BY_INTERNAL_CODE: dict[str, ErrorCode] = {
    ResourcesLockedError.code: PublicErrorCode.RESOURCES_LOCKED,
    NoMatchingClusterError.code: PublicErrorCode.NO_MATCHING_CLUSTER,
    MixedNetworksError.code: PublicErrorCode.MIXED_NETWORKS,
    DuplicateSitesError.code: PublicErrorCode.DUPLICATE_SITES,
    ResourceMismatchError.code: PublicErrorCode.RESOURCE_MISMATCH,
    ResourceMissingError.code: PublicErrorCode.RESOURCE_MISSING,
    ForeignResourcesError.code: PublicErrorCode.FOREIGN_RESOURCES,
    CrdbMembersMismatchError.code: PublicErrorCode.CRDB_MEMBERS_MISMATCH,
    LocalDatabaseMissingError.code: PublicErrorCode.LOCAL_DATABASE_MISSING,
    SitesDivergedError.code: PublicErrorCode.SITES_DIVERGED,
    InvalidChangeError.code: PublicErrorCode.INVALID_CHANGE,
    ValueAlreadyHeldError.code: PublicErrorCode.ALREADY_HELD,
    ResourceNotReadyError.code: PublicErrorCode.RESOURCE_NOT_READY,
    SiteStillAnswersError.code: PublicErrorCode.SITE_STILL_ANSWERS,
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
    SamePasswordUnconfirmedError.code: PublicErrorCode.CLUSTER_UNAVAILABLE,
    UpdateUnconfirmedError.code: PublicErrorCode.CLUSTER_REQUEST_FAILED,
    DatabaseActivationTimeoutError.code: PublicErrorCode.CLUSTER_TIMEOUT,
    DatabaseDeletionTimeoutError.code: PublicErrorCode.CLUSTER_TIMEOUT,
    ClusterActionTimeoutError.code: PublicErrorCode.CLUSTER_TIMEOUT,
    CrdbTaskFailedError.code: PublicErrorCode.CLUSTER_REQUEST_FAILED,
    CrdbTaskTimeoutError.code: PublicErrorCode.CLUSTER_TIMEOUT,
    CrdbTaskReadRefusedError.code: PublicErrorCode.CLUSTER_REQUEST_FAILED,
    CrdbLeftoverUnknownError.code: PublicErrorCode.CLUSTER_UNAVAILABLE,
    CrdbTaskUnansweredError.code: PublicErrorCode.CLUSTER_UNAVAILABLE,
    UnreadableClusterResponseError.code: PublicErrorCode.CLUSTER_UNAVAILABLE,
    ClusterClientUnansweredError.code: PublicErrorCode.CLUSTER_UNAVAILABLE,
    ClusterClientUnreachableError.code: PublicErrorCode.CLUSTER_UNAVAILABLE,
    ClusterClientConnectionFailedError.code: PublicErrorCode.CLUSTER_UNAVAILABLE,
    ClusterClientOutcomeUnknownError.code: PublicErrorCode.CLUSTER_UNAVAILABLE,
    ClusterClientTimeoutError.code: PublicErrorCode.CLUSTER_UNAVAILABLE,
    ClusterClientRejectedResponseError.code: PublicErrorCode.CLUSTER_UNAVAILABLE,
}


def public_error(
    *,
    code: PublicErrorCode,
    message: str,
    cluster_url: str | None = None,
    cluster_error_code: str | None = None,
    resources: list[ErrorResource] | None = None,
    fields: list[ErrorField] | None = None,
    diverged_fields: list[DivergedField] | None = None,
) -> PublicError:
    rule: ErrorCodeRule = ERROR_CODE_RULES[code]
    if not rule.shows_cluster_details:
        return PublicError(
            code=code,
            kind=rule.kind,
            message=message,
            resources=resources,
            fields=fields,
            diverged_fields=diverged_fields,
        )
    return PublicError(
        code=code,
        kind=rule.kind,
        message=message,
        cluster_url=cluster_url,
        cluster_error_code=cluster_error_code,
        resources=resources,
        fields=fields,
        diverged_fields=diverged_fields,
    )


def public_code_of(*, internal_code: str) -> ErrorCode:
    return PUBLIC_CODE_BY_INTERNAL_CODE.get(internal_code, PublicErrorCode.INTERNAL_ERROR)


def public_error_of(
    *, error: RedisEnterpriseServicesError, fallback_cluster_url: str | None = None
) -> PublicError:
    return public_error(
        code=operation_error_code(public_code_of(internal_code=error.code)),
        message=error.message,
        cluster_url=reported_cluster_url(error=error, fallback_cluster_url=fallback_cluster_url),
        cluster_error_code=error.cluster.error_code if error.cluster else None,
        resources=error.resources,
        fields=error.fields,
        diverged_fields=error.diverged_fields,
    )


def reported_cluster_url(
    *, error: RedisEnterpriseServicesError, fallback_cluster_url: str | None
) -> str | None:
    if error.cluster and error.cluster.url:
        return error.cluster.url
    return fallback_cluster_url


def rejection_error_of(
    *, error: RedisEnterpriseServicesError, fallback_cluster_url: str | None = None
) -> PublicError:
    published: PublicError = public_error_of(error=error, fallback_cluster_url=fallback_cluster_url)
    return internal_error() if published.code is PublicErrorCode.INTERNAL_ERROR else published


def internal_error() -> PublicError:
    return public_error(code=PublicErrorCode.INTERNAL_ERROR, message=INTERNAL_ERROR_MESSAGE)


def unexpected_error(*, error: BaseException) -> PublicError:
    return public_error(
        code=PublicErrorCode.INTERNAL_ERROR,
        message=UNEXPECTED_ERROR_MESSAGE.format(error_type=type(error).__name__),
    )
