import logging
from http import HTTPStatus
from urllib.parse import urlsplit, urlunsplit

from redis_enterprise_services.cluster.cluster_api_caller import ClusterApiCaller
from redis_enterprise_services.cluster.measured_cluster_request import measured_cluster_request
from redis_enterprise_services.cluster.models import ClusterTarget, SuccessfulClusterResponse
from redis_enterprise_services.cluster_client.client import ClusterClient
from redis_enterprise_services.dtos.cluster.cluster_answer import ClusterErrorAnswer
from redis_enterprise_services.dtos.cluster.cluster_messages import (
    ClusterCall,
    ClusterRequest,
    ClusterResponse,
)
from redis_enterprise_services.exceptions.base import (
    RedisEnterpriseServicesError,
    add_cluster_url_unless_known,
)
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError

logger: logging.Logger = logging.getLogger(name=__name__)


class ClusterClientApiCaller(ClusterApiCaller):
    def __init__(self, *, cluster_client: ClusterClient) -> None:
        self._cluster_client: ClusterClient = cluster_client

    def send(self, *, target: ClusterTarget, call: ClusterCall) -> SuccessfulClusterResponse:
        with measured_cluster_request(api_url=target.address.api_url, call=call):
            return self._send(target=target, call=call)

    def _send(self, *, target: ClusterTarget, call: ClusterCall) -> SuccessfulClusterResponse:
        request: ClusterRequest = ClusterRequest(
            method=call.method,
            url=cluster_url(api_url=target.address.api_url, path=call.path, query_string=call.query_string),
            credentials=target.credentials,
            body=call.body,
            cluster_state_id=call.cluster_state_id,
            crdb_task_id=call.crdb_task_id,
            result_ttl=call.result_ttl,
        )
        response: ClusterResponse = self._send_naming_the_cluster_on_error(target=target, request=request)
        if is_cluster_rejection(status_code=response.status_code):
            raise add_cluster_url_unless_known(
                error=cluster_rejection(request=request, response=response),
                cluster_url=target.address.api_url,
            )
        return SuccessfulClusterResponse(body=response.body, cluster_state_id=response.cluster_state_id)

    def _send_naming_the_cluster_on_error(
        self, *, target: ClusterTarget, request: ClusterRequest
    ) -> ClusterResponse:
        try:
            return self._cluster_client.send(network=target.address.network, request=request)
        except RedisEnterpriseServicesError as error:
            add_cluster_url_unless_known(error=error, cluster_url=target.address.api_url)
            raise


def is_cluster_rejection(*, status_code: int) -> bool:
    return status_code >= HTTPStatus.MULTIPLE_CHOICES


def cluster_url(*, api_url: str, path: str, query_string: str | None) -> str:
    url: str = api_url + path
    return f"{url}?{query_string}" if query_string else url


def cluster_rejection(*, request: ClusterRequest, response: ClusterResponse) -> ClusterRejectedRequestError:
    cluster_error_code: str | None = ClusterErrorAnswer.model_validate(obj=response.body).error_code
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
