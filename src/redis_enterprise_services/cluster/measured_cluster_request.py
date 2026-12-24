from collections.abc import Generator
from contextlib import contextmanager
from time import monotonic
from urllib.parse import urlsplit

from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterCall
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.telemetry.service_metrics import count_cluster_request

API_VERSION_SEGMENTS: int = 2
UID_PLACEHOLDER: str = "{uid}"


@contextmanager
def measured_cluster_request(*, api_url: str, call: ClusterCall) -> Generator[None]:
    started_at: float = monotonic()
    failure: RedisEnterpriseServicesError | None = None
    try:
        yield
    except RedisEnterpriseServicesError as error:
        failure = error
        raise
    finally:
        count_cluster_request(
            cluster=urlsplit(api_url).hostname or api_url,
            method=call.method,
            route=route_without_uids(path=call.path),
            error=failure,
            seconds=monotonic() - started_at,
        )


def route_without_uids(*, path: str) -> str:
    segments: list[str] = path.split(sep="/")
    version: list[str] = segments[:API_VERSION_SEGMENTS]
    return "/".join([*version, *(route_segment(segment=segment) for segment in segments[len(version) :])])


def route_segment(*, segment: str) -> str:
    return UID_PLACEHOLDER if any(character.isdigit() for character in segment) else segment
