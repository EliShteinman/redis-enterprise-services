from redis_enterprise_services.enums.errors import ApiErrorCode, ErrorCode, PublicErrorCode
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
    UnreadableClusterResponseError,
    UpdateUnconfirmedError,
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
    SitesDivergedError,
    ValueAlreadyHeldError,
)
from redis_enterprise_services.exceptions.saga import ResourcesLockedError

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
    ClusterClientRejectedResponseError.code: PublicErrorCode.CLUSTER_UNAVAILABLE,
}


def public_code_of(*, internal_code: str) -> ErrorCode:
    return PUBLIC_CODE_BY_INTERNAL_CODE.get(internal_code, PublicErrorCode.INTERNAL_ERROR)
