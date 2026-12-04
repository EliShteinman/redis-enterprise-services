import logging
from http.cookiejar import DefaultCookiePolicy

import requests
from urllib3.exceptions import ConnectTimeoutError, MaxRetryError, NewConnectionError

from redis_enterprise_services.config.service.cluster_client_settings import ClusterClientSettings
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterRequest, ClusterResponse
from redis_enterprise_services.edge.relay_messages import (
    encoded_json_body,
    relay_headers,
    unwrap_cluster_response,
)
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster_client import (
    ClusterClientOutcomeUnknownError,
    ClusterClientRejectedRequestError,
    ClusterClientUnreachableError,
)

logger: logging.Logger = logging.getLogger(name=__name__)

NOT_SENT_REQUEST_ERRORS: tuple[type[requests.RequestException], ...] = (
    requests.exceptions.InvalidURL,
    requests.exceptions.InvalidHeader,
    requests.exceptions.MissingSchema,
    requests.exceptions.InvalidSchema,
)


class EdgeClient:
    def __init__(self, *, settings: ClusterClientSettings, session: requests.Session) -> None:
        self._settings: ClusterClientSettings = settings
        self._session: requests.Session = session

    def send(self, *, network: str, request: ClusterRequest) -> ClusterResponse:
        request_line: str = f"{request.method} {request.url} through {network}"
        logger.debug(msg=request_line)
        try:
            relay_response: requests.Response = self._session.post(
                url=self._settings.url,
                headers=relay_headers(request=request, network=network),
                data=encoded_json_body(body=request.body),
                timeout=(
                    self._settings.connect_timeout.total_seconds(),
                    self._settings.request_timeout.total_seconds(),
                ),
                allow_redirects=False,
            )
        except requests.RequestException as error:
            logger.warning(msg=f"{request_line} failed: {error!r}")
            raise edge_error_for_transport_failure(network=network, error=error) from error
        return unwrap_cluster_response(relay_response=relay_response)


def session_without_cookies() -> requests.Session:
    session: requests.Session = requests.Session()
    session.cookies.set_policy(policy=DefaultCookiePolicy(allowed_domains=[]))
    return session


def edge_error_for_transport_failure(
    *, network: str, error: requests.RequestException
) -> RedisEnterpriseServicesError:
    if isinstance(error, NOT_SENT_REQUEST_ERRORS):
        return ClusterClientRejectedRequestError(
            message=f"the request to the edge proxy for {network} is invalid"
        )
    if failed_to_connect_to_edge_proxy(error=error):
        return ClusterClientUnreachableError(
            message=f"the edge proxy is unreachable, nothing was sent to {network}"
        )
    return ClusterClientOutcomeUnknownError(message=f"no answer from the relay of {network}")


def failed_to_connect_to_edge_proxy(*, error: requests.RequestException) -> bool:
    return any(
        isinstance(argument, MaxRetryError)
        and isinstance(argument.reason, (ConnectTimeoutError, NewConnectionError))
        for argument in error.args
    )
