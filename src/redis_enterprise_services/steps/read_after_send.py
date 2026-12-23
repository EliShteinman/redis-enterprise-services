from collections.abc import Callable

from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import (
    ClusterActionTimeoutError,
    DatabaseActivationTimeoutError,
    UpdateUnconfirmedError,
)


def read_after_send[T](*, read: Callable[[], T], sent: str) -> T:
    try:
        return read()
    except ClusterActionTimeoutError, DatabaseActivationTimeoutError:
        raise
    except RedisEnterpriseServicesError as error:
        raise UpdateUnconfirmedError(
            message=f"{sent} was sent, and reading what it changed failed: {error.message}",
            cluster=error.cluster,
        ) from error
