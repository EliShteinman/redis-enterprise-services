import pytest

from redis_enterprise_services.cluster.rejection_kind import is_definite_refusal
from redis_enterprise_services.cluster_failures.cluster_failure_classifier import ClusterFailureClassifier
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
    UnrestorableFieldsError,
    UpdateOutcomeUnclearError,
    UpdateUnconfirmedError,
    ValuesNotHeldError,
)
from redis_enterprise_services.exceptions.cluster_client import (
    ClusterClientConnectionFailedError,
    ClusterClientOutcomeUnknownError,
    ClusterClientRejectedRequestError,
    ClusterClientRejectedResponseError,
    ClusterClientTimeoutError,
    ClusterClientUnansweredError,
    ClusterClientUnreachableError,
)
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.exceptions.saga import ResourcesLockedError, StepNeedsManualInterventionError

TRANSIENT: FailureCategory = FailureCategory.TRANSIENT
FAILED: FailureCategory = FailureCategory.FAILED
OUTCOME_UNKNOWN: FailureCategory = FailureCategory.OUTCOME_UNKNOWN
MANUAL: FailureCategory = FailureCategory.REQUIRES_MANUAL_INTERVENTION


def rejected(*, status: int, error_code: str | None) -> ClusterRejectedRequestError:
    return ClusterRejectedRequestError(message="m", cluster_status_code=status, cluster_error_code=error_code)


def rejected_response(*, status: int | None) -> ClusterClientRejectedResponseError:
    return ClusterClientRejectedResponseError(message="m", cluster_status_code=status)


CATEGORIES_BY_ERROR: list[tuple[RedisEnterpriseServicesError, FailureCategory, FailureCategory]] = [
    (rejected(status=409, error_code="busy"), TRANSIENT, TRANSIENT),
    (rejected(status=503, error_code="db_busy"), TRANSIENT, TRANSIENT),
    (rejected(status=400, error_code="invalid"), FAILED, OUTCOME_UNKNOWN),
    (rejected(status=403, error_code=None), FAILED, OUTCOME_UNKNOWN),
    (rejected(status=404, error_code=None), FAILED, OUTCOME_UNKNOWN),
    (rejected(status=503, error_code=None), OUTCOME_UNKNOWN, TRANSIENT),
    (ClusterClientRejectedRequestError(message="m"), FAILED, OUTCOME_UNKNOWN),
    (ClusterActionFailedError(message="m"), FAILED, FAILED),
    (DatabaseCreationFailedError(message="m"), FAILED, FAILED),
    (IncompleteClusterObjectError(message="m"), FAILED, FAILED),
    (ValuesNotHeldError(message="m"), FAILED, FAILED),
    (DuplicateResourceNameError(message="m"), MANUAL, MANUAL),
    (UpdateOutcomeUnclearError(message="m"), MANUAL, MANUAL),
    (CrdbTaskIdMismatchError(message="m"), MANUAL, MANUAL),
    (StepNeedsManualInterventionError(message="m"), MANUAL, MANUAL),
    (CrdbTaskFailedError(message="m", cluster_error_code="db_create_failed"), FAILED, FAILED),
    (UnrestorableFieldsError(message="m"), FAILED, OUTCOME_UNKNOWN),
    (ClusterClientUnreachableError(message="m"), TRANSIENT, TRANSIENT),
    (ClusterClientConnectionFailedError(message="m"), OUTCOME_UNKNOWN, TRANSIENT),
    (ClusterClientOutcomeUnknownError(message="m"), OUTCOME_UNKNOWN, TRANSIENT),
    (ClusterClientTimeoutError(message="m"), OUTCOME_UNKNOWN, TRANSIENT),
    (ClusterClientUnansweredError(message="m"), OUTCOME_UNKNOWN, OUTCOME_UNKNOWN),
    (rejected_response(status=200), OUTCOME_UNKNOWN, OUTCOME_UNKNOWN),
    (rejected_response(status=None), OUTCOME_UNKNOWN, OUTCOME_UNKNOWN),
    (rejected_response(status=400), FAILED, OUTCOME_UNKNOWN),
    (rejected_response(status=409), FAILED, OUTCOME_UNKNOWN),
    (rejected_response(status=500), OUTCOME_UNKNOWN, OUTCOME_UNKNOWN),
    (ClusterActionTimeoutError(message="m"), OUTCOME_UNKNOWN, OUTCOME_UNKNOWN),
    (UpdateUnconfirmedError(message="m"), OUTCOME_UNKNOWN, TRANSIENT),
    (SamePasswordUnconfirmedError(message="m"), TRANSIENT, OUTCOME_UNKNOWN),
    (DatabaseActivationTimeoutError(message="m"), OUTCOME_UNKNOWN, OUTCOME_UNKNOWN),
    (DatabaseDeletionTimeoutError(message="m"), OUTCOME_UNKNOWN, OUTCOME_UNKNOWN),
    (UnreadableClusterResponseError(message="m"), OUTCOME_UNKNOWN, OUTCOME_UNKNOWN),
    (CrdbTaskTimeoutError(message="m"), OUTCOME_UNKNOWN, OUTCOME_UNKNOWN),
    (CrdbTaskReadRefusedError(message="m"), OUTCOME_UNKNOWN, OUTCOME_UNKNOWN),
    (CrdbTaskUnansweredError(message="m"), OUTCOME_UNKNOWN, OUTCOME_UNKNOWN),
    (CrdbLeftoverUnknownError(message="m"), OUTCOME_UNKNOWN, OUTCOME_UNKNOWN),
    (ConfigurationError(message="m"), FAILED, OUTCOME_UNKNOWN),
    (ResourcesLockedError(message="m"), FAILED, OUTCOME_UNKNOWN),
    (RedisEnterpriseServicesError(message="m"), FAILED, OUTCOME_UNKNOWN),
]


@pytest.fixture
def classifier() -> ClusterFailureClassifier:
    return ClusterFailureClassifier()


@pytest.mark.parametrize(
    argnames=("error", "expected"),
    argvalues=[(error, step_category) for error, step_category, _ in CATEGORIES_BY_ERROR],
)
def test_a_step_error_gets_its_failure_category(
    error: RedisEnterpriseServicesError, expected: FailureCategory, classifier: ClusterFailureClassifier
) -> None:
    assert classifier.classify_step_error(error=error) is expected


@pytest.mark.parametrize(
    argnames=("error", "expected"),
    argvalues=[(error, find_outcome_category) for error, _, find_outcome_category in CATEGORIES_BY_ERROR],
)
def test_a_find_outcome_error_gets_its_failure_category(
    error: RedisEnterpriseServicesError, expected: FailureCategory, classifier: ClusterFailureClassifier
) -> None:
    assert classifier.classify_find_outcome_error(error=error) is expected


@pytest.mark.parametrize(
    argnames="error",
    argvalues=[
        rejected(status=401, error_code=None),
        rejected(status=403, error_code="forbidden"),
        rejected(status=404, error_code="not_found"),
        rejected(status=409, error_code="busy"),
        rejected(status=503, error_code=None),
        ClusterClientRejectedRequestError(message="m"),
        rejected_response(status=403),
        rejected_response(status=200),
        ClusterClientUnreachableError(message="m"),
        ClusterClientConnectionFailedError(message="m"),
    ],
)
def test_a_definite_refusal_is_exactly_what_the_classifier_calls_failed(
    error: RedisEnterpriseServicesError, classifier: ClusterFailureClassifier
) -> None:
    assert is_definite_refusal(error=error) is (
        classifier.classify_step_error(error=error) is FailureCategory.FAILED
    )
