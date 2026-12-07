from collections.abc import Callable
from http import HTTPStatus

from redis_enterprise_services.consts.cluster_api import TRANSIENT_ERROR_CODES
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError
from redis_enterprise_services.exceptions.cluster_client import (
    ClusterClientConnectionFailedError,
    ClusterClientOutcomeUnknownError,
    ClusterClientRejectedRequestError,
    ClusterClientRejectedResponseError,
    ClusterClientUnreachableError,
)

CLUSTER_CLIENT_ERRORS_SAFE_TO_READ_AGAIN: tuple[type[RedisEnterpriseServicesError], ...] = (
    ClusterClientUnreachableError,
    ClusterClientConnectionFailedError,
    ClusterClientOutcomeUnknownError,
)


def is_server_failure(*, error: ClusterRejectedRequestError) -> bool:
    return error.cluster_status_code >= HTTPStatus.INTERNAL_SERVER_ERROR


def is_not_found(*, error: ClusterRejectedRequestError) -> bool:
    return error.cluster_status_code == HTTPStatus.NOT_FOUND


def has_transient_error_code(*, error: ClusterRejectedRequestError) -> bool:
    return error.cluster_error_code in TRANSIENT_ERROR_CODES


def is_cluster_refusal(*, error: ClusterClientRejectedResponseError) -> bool:
    status: int | None = error.cluster_status_code
    return status is not None and HTTPStatus.BAD_REQUEST <= status < HTTPStatus.INTERNAL_SERVER_ERROR


def is_definite_refusal(*, error: RedisEnterpriseServicesError) -> bool:
    if isinstance(error, ClusterClientRejectedResponseError):
        return is_cluster_refusal(error=error)
    if isinstance(error, (ClusterRejectedRequestError, ClusterClientRejectedRequestError)):
        return not is_safe_to_read_again(error=error)
    return False


def is_safe_to_read_again(*, error: RedisEnterpriseServicesError) -> bool:
    if isinstance(error, CLUSTER_CLIENT_ERRORS_SAFE_TO_READ_AGAIN):
        return True
    if isinstance(error, ClusterRejectedRequestError):
        return is_server_failure(error=error) or has_transient_error_code(error=error)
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
