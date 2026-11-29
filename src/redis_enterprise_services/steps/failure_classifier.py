from redis_enterprise_services.cluster.rejection_kind import (
    has_transient_error_code,
    is_cluster_refusal,
    is_safe_to_read_again,
    is_server_failure,
)
from redis_enterprise_services.config.redis_api.redis_api_settings import ClusterApiSettings
from redis_enterprise_services.enums.saga import FailureCategory
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import (
    ClusterActionFailedError,
    ClusterActionTimeoutError,
    ClusterRejectedRequestError,
    CrdbTaskFailedError,
    CrdbTaskIdMismatchError,
    CrdbTaskReadRefusedError,
    CrdbTaskTimeoutError,
    CrdbTaskUnansweredError,
    DatabaseActivationTimeoutError,
    DatabaseCreationFailedError,
    DatabaseDeletionTimeoutError,
    DuplicateResourceNameError,
    IncompleteClusterObjectError,
    UnreadableClusterResponseError,
    UpdateOutcomeUnclearError,
)
from redis_enterprise_services.exceptions.edge import (
    EdgeRejectedRequestError,
    EdgeRejectedResponseError,
    EdgeUnansweredError,
    EdgeUnreachableError,
)
from redis_enterprise_services.exceptions.saga import StepNeedsManualInterventionError
from redis_enterprise_services.saga.contract.failure import FailureClassifier

REQUIRES_MANUAL_INTERVENTION_ERRORS: tuple[type[RedisEnterpriseServicesError], ...] = (
    DuplicateResourceNameError,
    UpdateOutcomeUnclearError,
    CrdbTaskIdMismatchError,
    StepNeedsManualInterventionError,
)

CLUSTER_REPORTED_FAILURE_ERRORS: tuple[type[RedisEnterpriseServicesError], ...] = (
    ClusterActionFailedError,
    DatabaseCreationFailedError,
    IncompleteClusterObjectError,
    CrdbTaskFailedError,
)

FAILED_ERRORS: tuple[type[RedisEnterpriseServicesError], ...] = (
    EdgeRejectedRequestError,
    *CLUSTER_REPORTED_FAILURE_ERRORS,
)

NEVER_SENT_ERRORS: tuple[type[RedisEnterpriseServicesError], ...] = (EdgeUnreachableError,)

OUTCOME_UNKNOWN_ERRORS: tuple[type[RedisEnterpriseServicesError], ...] = (
    EdgeUnansweredError,
    ClusterActionTimeoutError,
    CrdbTaskTimeoutError,
    CrdbTaskReadRefusedError,
    CrdbTaskUnansweredError,
    DatabaseActivationTimeoutError,
    DatabaseDeletionTimeoutError,
    UnreadableClusterResponseError,
)


class ClusterFailureClassifier(FailureClassifier):
    def __init__(self, *, cluster_api: ClusterApiSettings) -> None:
        self._transient_codes: frozenset[str] = cluster_api.transient_error_codes

    def classify_step_error(self, *, error: RedisEnterpriseServicesError) -> FailureCategory:
        if isinstance(error, REQUIRES_MANUAL_INTERVENTION_ERRORS):
            return FailureCategory.REQUIRES_MANUAL_INTERVENTION
        if isinstance(error, ClusterRejectedRequestError):
            return classify_rejection(error=error, transient_codes=self._transient_codes)
        if isinstance(error, EdgeRejectedResponseError) and is_cluster_refusal(error=error):
            return FailureCategory.FAILED
        if isinstance(error, FAILED_ERRORS):
            return FailureCategory.FAILED
        if isinstance(error, NEVER_SENT_ERRORS):
            return FailureCategory.TRANSIENT
        if isinstance(error, OUTCOME_UNKNOWN_ERRORS):
            return FailureCategory.OUTCOME_UNKNOWN
        return FailureCategory.FAILED

    def classify_find_outcome_error(self, *, error: RedisEnterpriseServicesError) -> FailureCategory:
        if isinstance(error, REQUIRES_MANUAL_INTERVENTION_ERRORS):
            return FailureCategory.REQUIRES_MANUAL_INTERVENTION
        if isinstance(error, CLUSTER_REPORTED_FAILURE_ERRORS):
            return FailureCategory.FAILED
        if is_safe_to_read_again(error=error, transient_codes=self._transient_codes):
            return FailureCategory.TRANSIENT
        return FailureCategory.OUTCOME_UNKNOWN


def classify_rejection(
    *, error: ClusterRejectedRequestError, transient_codes: frozenset[str]
) -> FailureCategory:
    if has_transient_error_code(error=error, transient_codes=transient_codes):
        return FailureCategory.TRANSIENT
    if is_server_failure(error=error):
        return FailureCategory.OUTCOME_UNKNOWN
    return FailureCategory.FAILED
