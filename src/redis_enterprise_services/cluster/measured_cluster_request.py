from collections.abc import Generator
from contextlib import contextmanager
from time import monotonic
from urllib.parse import urlsplit

from redis_enterprise_services.cluster.rejection_kind import is_server_failure
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterCall
from redis_enterprise_services.enums.measured_result import ClusterRequestResult
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError
from redis_enterprise_services.telemetry.service_metrics import count_cluster_request

API_VERSION_SEGMENTS: int = 2
UID_PLACEHOLDER: str = "{uid}"


@contextmanager
def measured_cluster_request(*, api_url: str, call: ClusterCall) -> Generator[None]:
    started_at: float = monotonic()
    result: ClusterRequestResult = ClusterRequestResult.NO_ANSWER
    failure: RedisEnterpriseServicesError | None = None
    try:
        yield
        result = ClusterRequestResult.ANSWERED
    except RedisEnterpriseServicesError as error:
        failure = error
        result = result_of_failure(error=error)
        raise
    finally:
        count_call(
            api_url=api_url, call=call, result=result, failure=failure, seconds=monotonic() - started_at
        )


def count_call(
    *,
    api_url: str,
    call: ClusterCall,
    result: ClusterRequestResult,
    failure: RedisEnterpriseServicesError | None,
    seconds: float,
) -> None:
    count_cluster_request(
        cluster=urlsplit(api_url).hostname or api_url,
        method=call.method,
        route=route_without_uids(path=call.path),
        result=result,
        error=failure,
        seconds=seconds,
    )


def result_of_failure(*, error: RedisEnterpriseServicesError) -> ClusterRequestResult:
    if not isinstance(error, ClusterRejectedRequestError):
        return ClusterRequestResult.NO_ANSWER
    return (
        ClusterRequestResult.CLUSTER_FAILED
        if is_server_failure(error=error)
        else ClusterRequestResult.REFUSED
    )


def route_without_uids(*, path: str) -> str:
    segments: list[str] = path.split(sep="/")
    version: list[str] = segments[:API_VERSION_SEGMENTS]
    return "/".join([*version, *(route_segment(segment=segment) for segment in segments[len(version) :])])


def route_segment(*, segment: str) -> str:
    return UID_PLACEHOLDER if any(character.isdigit() for character in segment) else segment
