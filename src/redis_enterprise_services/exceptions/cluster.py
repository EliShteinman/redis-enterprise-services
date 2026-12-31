from typing import ClassVar

from redis_enterprise_services.exceptions.base import ClusterErrorDetails, RedisEnterpriseServicesError


class ClusterRejectedRequestError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "cluster_rejected_request"

    def __init__(self, *, message: str, cluster_status_code: int, cluster_error_code: str | None) -> None:
        super().__init__(message=message, cluster=ClusterErrorDetails(error_code=cluster_error_code))
        self.cluster_status_code: int = cluster_status_code

    @property
    def cluster_error_code(self) -> str | None:
        return self.cluster.error_code if self.cluster else None


class DatabaseActivationTimeoutError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "database_activation_timeout"


class UnrestorableFieldsError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "unrestorable_fields"


class UpdateOutcomeUnclearError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "update_outcome_unclear"


class SamePasswordUnconfirmedError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "same_password_unconfirmed"


class UpdateUnconfirmedError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "update_unconfirmed"


class DatabaseDeletionTimeoutError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "database_deletion_timeout"


class DatabaseCreationFailedError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "database_creation_failed"


class ClusterActionFailedError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "cluster_action_failed"


class ClusterActionTimeoutError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "cluster_action_timeout"


class DuplicateResourceNameError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "duplicate_resource_name"


class IncompleteClusterObjectError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "incomplete_cluster_object"


class ValuesNotHeldError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "values_not_held"


class UnreadableClusterResponseError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "unreadable_cluster_response"


class CrdbTaskFailedError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "crdb_task_failed"

    def __init__(self, *, message: str, cluster_error_code: str | None) -> None:
        super().__init__(message=message, cluster=ClusterErrorDetails(error_code=cluster_error_code))


class CrdbTaskTimeoutError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "crdb_task_timeout"


class CrdbTaskReadRefusedError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "crdb_task_read_refused"


class CrdbTaskUnansweredError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "crdb_task_unanswered"


class CrdbLeftoverUnknownError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "crdb_leftover_unknown"


class CrdbTaskIdMismatchError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "crdb_task_id_mismatch"
