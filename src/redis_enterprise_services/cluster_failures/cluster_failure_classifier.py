from redis_enterprise_services.cluster.rejection_kind import (
    has_transient_error_code,
    is_cluster_refusal,
    is_safe_to_read_again,
    is_server_failure,
)
from redis_enterprise_services.cluster_failures.failure_rule import (
    FailureRule,
    first_matching_category,
    instance_of,
)
from redis_enterprise_services.enums.saga import FailureCategory
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import (
    ClusterActionFailedError,
    ClusterActionTimeoutError,
    ClusterRejectedRequestError,
    CrdbLeftoverUnknownError,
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
    SamePasswordUnconfirmedError,
    UnreadableClusterResponseError,
    UpdateOutcomeUnclearError,
    UpdateUnconfirmedError,
    ValuesNotHeldError,
)
from redis_enterprise_services.exceptions.cluster_client import (
    ClusterClientRejectedRequestError,
    ClusterClientRejectedResponseError,
    ClusterClientUnansweredError,
    ClusterClientUnreachableError,
)
from redis_enterprise_services.exceptions.saga import StepNeedsManualInterventionError
from redis_enterprise_services.saga.contract.failure import FailureClassifier


def is_transient_rejection(error: RedisEnterpriseServicesError) -> bool:
    return isinstance(error, ClusterRejectedRequestError) and has_transient_error_code(error=error)


def is_server_rejection(error: RedisEnterpriseServicesError) -> bool:
    return isinstance(error, ClusterRejectedRequestError) and is_server_failure(error=error)


def is_refusal_behind_the_cluster_client(error: RedisEnterpriseServicesError) -> bool:
    return isinstance(error, ClusterClientRejectedResponseError) and is_cluster_refusal(error=error)


def can_read_again(error: RedisEnterpriseServicesError) -> bool:
    return is_safe_to_read_again(error=error)


NEEDS_MANUAL_INTERVENTION: FailureRule = FailureRule(
    matches=instance_of(
        DuplicateResourceNameError,
        UpdateOutcomeUnclearError,
        CrdbTaskIdMismatchError,
        StepNeedsManualInterventionError,
    ),
    category=FailureCategory.REQUIRES_MANUAL_INTERVENTION,
)

REPORTED_BY_THE_CLUSTER: FailureRule = FailureRule(
    matches=instance_of(
        ClusterActionFailedError,
        DatabaseCreationFailedError,
        IncompleteClusterObjectError,
        ValuesNotHeldError,
        CrdbTaskFailedError,
    ),
    category=FailureCategory.FAILED,
)

STEP_ERROR_RULES: tuple[FailureRule, ...] = (
    NEEDS_MANUAL_INTERVENTION,
    FailureRule(matches=is_transient_rejection, category=FailureCategory.TRANSIENT),
    FailureRule(matches=is_server_rejection, category=FailureCategory.OUTCOME_UNKNOWN),
    FailureRule(matches=instance_of(ClusterRejectedRequestError), category=FailureCategory.FAILED),
    FailureRule(matches=is_refusal_behind_the_cluster_client, category=FailureCategory.FAILED),
    FailureRule(matches=instance_of(ClusterClientRejectedRequestError), category=FailureCategory.FAILED),
    REPORTED_BY_THE_CLUSTER,
    FailureRule(
        matches=instance_of(ClusterClientUnreachableError, SamePasswordUnconfirmedError),
        category=FailureCategory.TRANSIENT,
    ),
    FailureRule(
        matches=instance_of(
            ClusterClientUnansweredError,
            ClusterActionTimeoutError,
            CrdbTaskTimeoutError,
            CrdbTaskReadRefusedError,
            CrdbTaskUnansweredError,
            CrdbLeftoverUnknownError,
            DatabaseActivationTimeoutError,
            DatabaseDeletionTimeoutError,
            UnreadableClusterResponseError,
            UpdateUnconfirmedError,
        ),
        category=FailureCategory.OUTCOME_UNKNOWN,
    ),
)

FIND_OUTCOME_ERROR_RULES: tuple[FailureRule, ...] = (
    NEEDS_MANUAL_INTERVENTION,
    REPORTED_BY_THE_CLUSTER,
    FailureRule(matches=can_read_again, category=FailureCategory.TRANSIENT),
    FailureRule(matches=instance_of(UpdateUnconfirmedError), category=FailureCategory.TRANSIENT),
)


class ClusterFailureClassifier(FailureClassifier):
    def classify_step_error(self, *, error: RedisEnterpriseServicesError) -> FailureCategory:
        return first_matching_category(rules=STEP_ERROR_RULES, error=error, otherwise=FailureCategory.FAILED)

    def classify_find_outcome_error(self, *, error: RedisEnterpriseServicesError) -> FailureCategory:
        return first_matching_category(
            rules=FIND_OUTCOME_ERROR_RULES, error=error, otherwise=FailureCategory.OUTCOME_UNKNOWN
        )
