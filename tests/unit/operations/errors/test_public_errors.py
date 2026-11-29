from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.exceptions.base import ClusterErrorDetails
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError
from redis_enterprise_services.exceptions.planning import NameTakenError
from redis_enterprise_services.exceptions.saga import InvalidPlanError
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.operations.errors.public_errors import (
    public_error_of,
    rejection_error_of,
    unexpected_error,
)

REJECTED: ClusterRejectedRequestError = ClusterRejectedRequestError(
    message="m", cluster_status_code=409, cluster_error_code="busy"
)


def test_an_error_is_published_with_the_public_code_and_kind_of_its_exception(
    error_settings: ErrorSettings,
) -> None:
    published: PublicError = public_error_of(errors=error_settings, error=REJECTED)

    assert (published.code, published.kind) == ("cluster_request_failed", "known_failure")


def test_only_a_code_that_shows_cluster_details_names_the_cluster(error_settings: ErrorSettings) -> None:
    published_cluster_urls: list[str | None] = [
        public_error_of(
            errors=error_settings, error=error, fallback_cluster_url="https://c1:9443"
        ).cluster_url
        for error in (REJECTED, NameTakenError(message="m"))
    ]

    assert published_cluster_urls == ["https://c1:9443", None]


def test_a_rejection_with_no_public_code_shows_only_the_fixed_internal_message(
    error_settings: ErrorSettings,
) -> None:
    rejection: PublicError = rejection_error_of(
        errors=error_settings, error=InvalidPlanError(message="plan details")
    )

    assert rejection.message == "internal error"


def test_an_unexpected_error_shows_its_type_without_its_text(error_settings: ErrorSettings) -> None:
    published: PublicError = unexpected_error(errors=error_settings, error=KeyError("missing-key"))

    assert published.message == "internal error: unexpected KeyError"


def test_the_cluster_an_error_came_from_wins_over_the_cluster_the_caller_assumed(
    error_settings: ErrorSettings,
) -> None:
    error: ClusterRejectedRequestError = ClusterRejectedRequestError(
        message="m", cluster_status_code=400, cluster_error_code="x"
    )
    error.cluster = ClusterErrorDetails(url="https://c2:9443", error_code="x")

    assert (
        public_error_of(
            errors=error_settings, error=error, fallback_cluster_url="https://c1:9443"
        ).cluster_url
        == "https://c2:9443"
    )
