from collections.abc import Callable
from http import HTTPStatus

from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError
from redis_enterprise_services.exceptions.edge import (
    EdgeConnectionFailedError,
    EdgeOutcomeUnknownError,
    EdgeRejectedRequestError,
    EdgeRejectedResponseError,
    EdgeUnreachableError,
)

EDGE_ERRORS_SAFE_TO_READ_AGAIN: tuple[type[RedisEnterpriseServicesError], ...] = (
    EdgeUnreachableError,
    EdgeConnectionFailedError,
    EdgeOutcomeUnknownError,
)


def is_server_failure(*, error: ClusterRejectedRequestError) -> bool:
    return error.cluster_status_code >= HTTPStatus.INTERNAL_SERVER_ERROR


def is_not_found(*, error: ClusterRejectedRequestError) -> bool:
    return error.cluster_status_code == HTTPStatus.NOT_FOUND


def has_transient_error_code(*, error: ClusterRejectedRequestError, transient_codes: frozenset[str]) -> bool:
    return error.cluster_error_code in transient_codes


def is_cluster_refusal(*, error: EdgeRejectedResponseError) -> bool:
    status: int | None = error.cluster_status_code
    return status is not None and HTTPStatus.BAD_REQUEST <= status < HTTPStatus.INTERNAL_SERVER_ERROR


def is_safe_to_read_again(*, error: RedisEnterpriseServicesError, transient_codes: frozenset[str]) -> bool:
    if isinstance(error, EDGE_ERRORS_SAFE_TO_READ_AGAIN):
        return True
    if isinstance(error, ClusterRejectedRequestError):
        return is_server_failure(error=error) or has_transient_error_code(
            error=error, transient_codes=transient_codes
        )
    return False


def none_if_not_found[T](*, call: Callable[[], T]) -> T | None:
    try:
        return call()
    except ClusterRejectedRequestError as error:
        if not is_not_found(error=error):
            raise
        return None


def is_gone(*, call: Callable[[], object]) -> bool:
    try:
        call()
    except ClusterRejectedRequestError as error:
        if not is_not_found(error=error):
            raise
        return True
    return False


def is_definite_refusal(*, error: RedisEnterpriseServicesError, transient_codes: frozenset[str]) -> bool:
    if isinstance(error, EdgeRejectedRequestError):
        return True
    if isinstance(error, EdgeRejectedResponseError):
        return is_cluster_refusal(error=error)
    if isinstance(error, ClusterRejectedRequestError):
        return not is_server_failure(error=error) and not has_transient_error_code(
            error=error, transient_codes=transient_codes
        )
    return False
