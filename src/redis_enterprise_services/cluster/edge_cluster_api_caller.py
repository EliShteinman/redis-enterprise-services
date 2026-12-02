import logging
from datetime import timedelta
from http import HTTPMethod, HTTPStatus
from urllib.parse import urlsplit, urlunsplit

from pydantic import JsonValue

from redis_enterprise_services.cluster.bodies import string_field
from redis_enterprise_services.cluster.models import ClusterTarget, SuccessfulClusterResponse
from redis_enterprise_services.consts.cluster_api import ERROR_CODE_FIELD
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterRequest, ClusterResponse
from redis_enterprise_services.edge.client import EdgeClient
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError, with_cluster_url
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError

logger: logging.Logger = logging.getLogger(name=__name__)


class EdgeClusterApiCaller:
    def __init__(self, *, edge_client: EdgeClient) -> None:
        self._edge_client: EdgeClient = edge_client

    def send(
        self,
        *,
        target: ClusterTarget,
        method: HTTPMethod,
        path: str,
        query_string: str | None = None,
        body: JsonValue | None = None,
        cluster_state_id: int | None = None,
        crdb_task_id: str | None = None,
        result_ttl: timedelta | None = None,
    ) -> SuccessfulClusterResponse:
        request: ClusterRequest = ClusterRequest(
            method=method,
            url=cluster_url(api_url=target.address.api_url, path=path, query_string=query_string),
            credentials=target.credentials,
            body=body,
            cluster_state_id=cluster_state_id,
            crdb_task_id=crdb_task_id,
            result_ttl=result_ttl,
        )
        response: ClusterResponse = self._sent_naming_the_cluster_on_error(target=target, request=request)
        if is_cluster_rejection(status_code=response.status_code):
            raise with_cluster_url(
                error=cluster_rejection(request=request, response=response),
                cluster_url=target.address.api_url,
            )
        return SuccessfulClusterResponse(body=response.body, cluster_state_id=response.cluster_state_id)

    def _sent_naming_the_cluster_on_error(
        self, *, target: ClusterTarget, request: ClusterRequest
    ) -> ClusterResponse:
        try:
            return self._edge_client.send(network=target.address.network, request=request)
        except RedisEnterpriseServicesError as error:
            with_cluster_url(error=error, cluster_url=target.address.api_url)
            raise


def is_cluster_rejection(*, status_code: int) -> bool:
    return status_code >= HTTPStatus.MULTIPLE_CHOICES


def cluster_url(*, api_url: str, path: str, query_string: str | None) -> str:
    url: str = api_url + path
    return f"{url}?{query_string}" if query_string else url


def cluster_rejection(*, request: ClusterRequest, response: ClusterResponse) -> ClusterRejectedRequestError:
    cluster_error_code: str | None = string_field(body=response.body, name=ERROR_CODE_FIELD)
    refused_with: str = f"was refused with status {response.status_code}"
    refusal: str = f"{request.method} {url_without_query(url=request.url)} {refused_with}"
    logger.info(msg=f"{request.method} {request.url} {refused_with}: {response.body}")
    return ClusterRejectedRequestError(
        message=refusal if cluster_error_code is None else f"{refusal} ({cluster_error_code})",
        cluster_status_code=response.status_code,
        cluster_error_code=cluster_error_code,
    )


def url_without_query(*, url: str) -> str:
    return urlunsplit(urlsplit(url)._replace(query="", fragment=""))
