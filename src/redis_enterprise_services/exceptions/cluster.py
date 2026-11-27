from typing import ClassVar

from redis_enterprise_services.contract.error_codes import ErrorCode
from redis_enterprise_services.enums.errors import PublicErrorCode
from redis_enterprise_services.exceptions.base import ClusterErrorDetails, RedisEnterpriseServicesError


class ClusterRejectedRequestError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "cluster_rejected_request"
    public_code: ClassVar[ErrorCode] = PublicErrorCode.CLUSTER_REQUEST_FAILED

    def __init__(self, *, message: str, cluster_status_code: int, cluster_error_code: str | None) -> None:
        super().__init__(message=message, cluster=ClusterErrorDetails(error_code=cluster_error_code))
        self.cluster_status_code: int = cluster_status_code
        self.cluster_error_code: str | None = cluster_error_code


class DatabaseActivationTimeoutError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "database_activation_timeout"
    public_code: ClassVar[ErrorCode] = PublicErrorCode.CLUSTER_TIMEOUT


class UnrestorableFieldsError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "unrestorable_fields"


class UpdateOutcomeUnclearError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "update_outcome_unclear"


class DatabaseDeletionTimeoutError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "database_deletion_timeout"
    public_code: ClassVar[ErrorCode] = PublicErrorCode.CLUSTER_TIMEOUT


class DatabaseCreationFailedError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "database_creation_failed"
    public_code: ClassVar[ErrorCode] = PublicErrorCode.CLUSTER_REQUEST_FAILED


class ClusterActionFailedError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "cluster_action_failed"
    public_code: ClassVar[ErrorCode] = PublicErrorCode.CLUSTER_REQUEST_FAILED


class ClusterActionTimeoutError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "cluster_action_timeout"
    public_code: ClassVar[ErrorCode] = PublicErrorCode.CLUSTER_TIMEOUT


class DuplicateResourceNameError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "duplicate_resource_name"


class IncompleteClusterObjectError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "incomplete_cluster_object"
    public_code: ClassVar[ErrorCode] = PublicErrorCode.CLUSTER_REQUEST_FAILED


class UnreadableClusterResponseError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "unreadable_cluster_response"
    public_code: ClassVar[ErrorCode] = PublicErrorCode.CLUSTER_UNAVAILABLE


class CrdbTaskFailedError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "crdb_task_failed"
    public_code: ClassVar[ErrorCode] = PublicErrorCode.CLUSTER_REQUEST_FAILED

    def __init__(self, *, message: str, cluster_error_code: str | None) -> None:
        super().__init__(message=message, cluster=ClusterErrorDetails(error_code=cluster_error_code))


class CrdbTaskTimeoutError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "crdb_task_timeout"
    public_code: ClassVar[ErrorCode] = PublicErrorCode.CLUSTER_TIMEOUT


class CrdbTaskIdMismatchError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "crdb_task_id_mismatch"
