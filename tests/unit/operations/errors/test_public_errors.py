from redis_enterprise_services.exceptions.base import ClusterErrorDetails, DivergedField, SiteValue
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError
from redis_enterprise_services.exceptions.cluster_client import ClusterClientTimeoutError
from redis_enterprise_services.exceptions.planning import NameTakenError, SitesDivergedError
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


def test_an_error_is_published_with_the_public_code_and_kind_of_its_exception() -> None:
    published: PublicError = public_error_of(error=REJECTED)

    assert (published.code, published.kind) == ("cluster_request_failed", "known_failure")


def test_a_cluster_that_did_not_answer_in_time_is_unavailable() -> None:
    assert public_error_of(error=ClusterClientTimeoutError(message="m")).code == "cluster_unavailable"


def test_only_a_code_that_shows_cluster_details_names_the_cluster() -> None:
    published_cluster_urls: list[str | None] = [
        public_error_of(error=error, fallback_cluster_url="https://c1:9443").cluster_url
        for error in (REJECTED, NameTakenError(message="m"))
    ]

    assert published_cluster_urls == ["https://c1:9443", None]


def test_a_rejection_with_no_public_code_shows_only_the_fixed_internal_message() -> None:
    rejection: PublicError = rejection_error_of(error=InvalidPlanError(message="plan details"))

    assert rejection.message == "internal error"


def test_an_unexpected_error_shows_its_type_without_its_text() -> None:
    published: PublicError = unexpected_error(error=KeyError("missing-key"))

    assert published.message == "internal error: unexpected KeyError"


def test_the_cluster_an_error_came_from_wins_over_the_cluster_the_caller_assumed() -> None:
    error: ClusterRejectedRequestError = ClusterRejectedRequestError(
        message="m", cluster_status_code=400, cluster_error_code="x"
    )
    error.cluster = ClusterErrorDetails(url="https://c2:9443", error_code="x")

    assert (
        public_error_of(error=error, fallback_cluster_url="https://c1:9443").cluster_url == "https://c2:9443"
    )


def test_diverged_sites_are_published_with_the_value_of_every_site() -> None:
    diverged: DivergedField = DivergedField(
        field="eviction_policy",
        stored="noeviction",
        sites=[
            SiteValue(cluster_url="https://c1:9443", value="noeviction"),
            SiteValue(cluster_url="https://c2:9443", value="allkeys-lru"),
        ],
    )

    published: PublicError = public_error_of(
        error=SitesDivergedError(message="m", diverged_fields=[diverged])
    )

    assert published.diverged_fields == [diverged]
