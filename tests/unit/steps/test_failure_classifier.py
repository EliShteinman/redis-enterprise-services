import pytest

from redis_enterprise_services.cluster.rejection_kind import is_definite_refusal
from redis_enterprise_services.config.service_config import ServiceConfig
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
    UnreadableClusterResponseError,
    UnrestorableFieldsError,
    UpdateOutcomeUnclearError,
)
from redis_enterprise_services.exceptions.edge import (
    EdgeConnectionFailedError,
    EdgeOutcomeUnknownError,
    EdgeRejectedRequestError,
    EdgeRejectedResponseError,
    EdgeUnreachableError,
)
from redis_enterprise_services.exceptions.saga import StepNeedsManualInterventionError
from redis_enterprise_services.steps.failure_classifier import ClusterFailureClassifier


@pytest.fixture
def classifier(service_config: ServiceConfig) -> ClusterFailureClassifier:
    return ClusterFailureClassifier(cluster_api=service_config.cluster_api)


@pytest.mark.parametrize(
    argnames=("error", "expected"),
    argvalues=[
        (
            ClusterRejectedRequestError(message="m", cluster_status_code=409, cluster_error_code="busy"),
            FailureCategory.TRANSIENT,
        ),
        (
            ClusterRejectedRequestError(message="m", cluster_status_code=400, cluster_error_code="invalid"),
            FailureCategory.FAILED,
        ),
        (
            ClusterRejectedRequestError(message="m", cluster_status_code=503, cluster_error_code=None),
            FailureCategory.OUTCOME_UNKNOWN,
        ),
        (EdgeRejectedRequestError(message="m"), FailureCategory.FAILED),
        (ClusterActionFailedError(message="m"), FailureCategory.FAILED),
        (DatabaseCreationFailedError(message="m"), FailureCategory.FAILED),
        (DuplicateResourceNameError(message="m"), FailureCategory.REQUIRES_MANUAL_INTERVENTION),
        (UpdateOutcomeUnclearError(message="m"), FailureCategory.REQUIRES_MANUAL_INTERVENTION),
        (CrdbTaskIdMismatchError(message="m"), FailureCategory.REQUIRES_MANUAL_INTERVENTION),
        (StepNeedsManualInterventionError(message="m"), FailureCategory.REQUIRES_MANUAL_INTERVENTION),
        (CrdbTaskFailedError(message="m", cluster_error_code="db_create_failed"), FailureCategory.FAILED),
        (CrdbTaskTimeoutError(message="m"), FailureCategory.OUTCOME_UNKNOWN),
        (UnrestorableFieldsError(message="m"), FailureCategory.FAILED),
        (EdgeUnreachableError(message="m"), FailureCategory.TRANSIENT),
        (EdgeConnectionFailedError(message="m"), FailureCategory.OUTCOME_UNKNOWN),
        (EdgeOutcomeUnknownError(message="m"), FailureCategory.OUTCOME_UNKNOWN),
        (EdgeRejectedResponseError(message="m", cluster_status_code=200), FailureCategory.OUTCOME_UNKNOWN),
        (EdgeRejectedResponseError(message="m", cluster_status_code=None), FailureCategory.OUTCOME_UNKNOWN),
        (EdgeRejectedResponseError(message="m", cluster_status_code=409), FailureCategory.FAILED),
        (ClusterActionTimeoutError(message="m"), FailureCategory.OUTCOME_UNKNOWN),
        (DatabaseActivationTimeoutError(message="m"), FailureCategory.OUTCOME_UNKNOWN),
        (DatabaseDeletionTimeoutError(message="m"), FailureCategory.OUTCOME_UNKNOWN),
        (UnreadableClusterResponseError(message="m"), FailureCategory.OUTCOME_UNKNOWN),
        (CrdbTaskReadRefusedError(message="m"), FailureCategory.OUTCOME_UNKNOWN),
        (CrdbTaskUnansweredError(message="m"), FailureCategory.OUTCOME_UNKNOWN),
    ],
)
def test_a_step_error_gets_its_failure_category(
    error: RedisEnterpriseServicesError, expected: FailureCategory, classifier: ClusterFailureClassifier
) -> None:
    assert classifier.classify_step_error(error=error) is expected


@pytest.mark.parametrize(
    argnames=("error", "expected"),
    argvalues=[
        (DuplicateResourceNameError(message="m"), FailureCategory.REQUIRES_MANUAL_INTERVENTION),
        (UpdateOutcomeUnclearError(message="m"), FailureCategory.REQUIRES_MANUAL_INTERVENTION),
        (CrdbTaskIdMismatchError(message="m"), FailureCategory.REQUIRES_MANUAL_INTERVENTION),
        (StepNeedsManualInterventionError(message="m"), FailureCategory.REQUIRES_MANUAL_INTERVENTION),
        (ClusterActionFailedError(message="m"), FailureCategory.FAILED),
        (DatabaseCreationFailedError(message="m"), FailureCategory.FAILED),
        (EdgeOutcomeUnknownError(message="m"), FailureCategory.TRANSIENT),
        (EdgeConnectionFailedError(message="m"), FailureCategory.TRANSIENT),
        (EdgeUnreachableError(message="m"), FailureCategory.TRANSIENT),
        (EdgeRejectedResponseError(message="m", cluster_status_code=200), FailureCategory.OUTCOME_UNKNOWN),
        (
            ClusterRejectedRequestError(message="m", cluster_status_code=409, cluster_error_code="busy"),
            FailureCategory.TRANSIENT,
        ),
        (
            ClusterRejectedRequestError(message="m", cluster_status_code=503, cluster_error_code=None),
            FailureCategory.TRANSIENT,
        ),
        (
            ClusterRejectedRequestError(message="m", cluster_status_code=403, cluster_error_code=None),
            FailureCategory.OUTCOME_UNKNOWN,
        ),
        (ClusterActionTimeoutError(message="m"), FailureCategory.OUTCOME_UNKNOWN),
        (CrdbTaskReadRefusedError(message="m"), FailureCategory.OUTCOME_UNKNOWN),
        (CrdbTaskUnansweredError(message="m"), FailureCategory.OUTCOME_UNKNOWN),
    ],
)
def test_a_find_outcome_error_gets_its_failure_category(
    error: RedisEnterpriseServicesError, expected: FailureCategory, classifier: ClusterFailureClassifier
) -> None:
    assert classifier.classify_find_outcome_error(error=error) is expected


@pytest.mark.parametrize(
    argnames="error",
    argvalues=[
        ClusterRejectedRequestError(message="m", cluster_status_code=401, cluster_error_code=None),
        ClusterRejectedRequestError(message="m", cluster_status_code=403, cluster_error_code="forbidden"),
        ClusterRejectedRequestError(message="m", cluster_status_code=404, cluster_error_code="not_found"),
        ClusterRejectedRequestError(message="m", cluster_status_code=409, cluster_error_code="busy"),
        ClusterRejectedRequestError(message="m", cluster_status_code=503, cluster_error_code=None),
        EdgeRejectedRequestError(message="m"),
        EdgeRejectedResponseError(message="m", cluster_status_code=403),
        EdgeRejectedResponseError(message="m", cluster_status_code=200),
        EdgeUnreachableError(message="m"),
        EdgeConnectionFailedError(message="m"),
    ],
)
def test_a_definite_refusal_is_exactly_what_the_classifier_calls_failed(
    error: RedisEnterpriseServicesError, classifier: ClusterFailureClassifier, service_config: ServiceConfig
) -> None:
    assert is_definite_refusal(
        error=error, transient_codes=service_config.cluster_api.transient_error_codes
    ) is (classifier.classify_step_error(error=error) is FailureCategory.FAILED)
