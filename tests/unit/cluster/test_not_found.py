import pytest

from redis_enterprise_services.cluster.rejection_kind import is_gone, none_if_not_found
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError


def refused_with(*, status: int) -> None:
    raise ClusterRejectedRequestError(message="m", cluster_status_code=status, cluster_error_code=None)


def test_a_404_means_gone() -> None:
    assert (
        none_if_not_found(call=lambda: refused_with(status=404)),
        is_gone(call=lambda: refused_with(status=404)),
    ) == (
        None,
        True,
    )


def test_another_refusal_is_raised() -> None:
    with pytest.raises(expected_exception=ClusterRejectedRequestError):
        is_gone(call=lambda: refused_with(status=409))
