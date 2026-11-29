import base64
import json
import logging

import requests
from pydantic import JsonValue
from requests.structures import CaseInsensitiveDict

from redis_enterprise_services.config.service.edge_settings import EdgeSettings, RelayErrorCodes, RelayHeaders
from redis_enterprise_services.edge.models import ClusterRequest, ClusterResponse
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.edge import (
    EdgeConnectionFailedError,
    EdgeOutcomeUnknownError,
    EdgeRejectedRequestError,
    EdgeRejectedResponseError,
)

logger: logging.Logger = logging.getLogger(name=__name__)

TEXT_ENCODING: str = "utf-8"


def relay_headers(*, settings: EdgeSettings, request: ClusterRequest, network: str) -> dict[str, str]:
    headers: RelayHeaders = settings.headers
    optional: dict[str, object] = {
        headers.cluster_state_id: request.cluster_state_id,
        headers.crdb_task_id: request.crdb_task_id,
        headers.result_ttl: None if request.result_ttl is None else int(request.result_ttl.total_seconds()),
    }
    return {
        headers.network: network,
        headers.cluster_method: request.method,
        headers.cluster_url: request.url,
        headers.cluster_authorization: basic_authorization(
            username=request.credentials.username, password=request.credentials.password.get_secret_value()
        ),
        headers.content_type: settings.request_content_type,
    } | {name: str(value) for name, value in optional.items() if value is not None}


def basic_authorization(*, username: str, password: str) -> str:
    token: str = base64.b64encode(f"{username}:{password}".encode(TEXT_ENCODING)).decode(TEXT_ENCODING)
    return f"Basic {token}"


def encoded_json_body(*, body: JsonValue | None) -> bytes | None:
    return None if body is None else json.dumps(obj=body).encode(TEXT_ENCODING)


def unwrap_cluster_response(*, settings: EdgeSettings, relay_response: requests.Response) -> ClusterResponse:
    edge_error_code: str | None = relay_response.headers.get(settings.headers.edge_error_code)
    if edge_error_code is not None:
        error: RedisEnterpriseServicesError = edge_error(
            settings=settings, edge_error_code=edge_error_code, relay_response=relay_response
        )
        logger.warning(msg=f"{error.message}: {relay_response.text}")
        raise error
    return ClusterResponse(
        status_code=relay_response.status_code,
        body=decoded_body(relay_response=relay_response),
        cluster_state_id=optional_int_header(
            headers=relay_response.headers, name=settings.headers.returned_cluster_state_id
        ),
    )


def edge_error(
    *, settings: EdgeSettings, edge_error_code: str, relay_response: requests.Response
) -> RedisEnterpriseServicesError:
    message: str = f"the relay answered {relay_response.status_code} {edge_error_code}"
    error_type: type[RedisEnterpriseServicesError] = edge_error_type_by_code(codes=settings.error_codes).get(
        edge_error_code, EdgeOutcomeUnknownError
    )
    if error_type is EdgeRejectedResponseError:
        cluster_status_code: int | None = optional_int_header(
            headers=relay_response.headers, name=settings.headers.cluster_status_code
        )
        return EdgeRejectedResponseError(
            message=f"{message} (cluster status {cluster_status_code})",
            cluster_status_code=cluster_status_code,
        )
    return error_type(message=message)


def edge_error_type_by_code(*, codes: RelayErrorCodes) -> dict[str, type[RedisEnterpriseServicesError]]:
    return {
        codes.invalid_request: EdgeRejectedRequestError,
        codes.unauthorized: EdgeRejectedRequestError,
        codes.connection_failed: EdgeConnectionFailedError,
        codes.response_rejected: EdgeRejectedResponseError,
    }


def decoded_body(*, relay_response: requests.Response) -> JsonValue | None:
    if not relay_response.content:
        return None
    try:
        return relay_response.json()
    except requests.JSONDecodeError as error:
        message: str = (
            f"answered {relay_response.status_code} with a body that is not JSON and no edge error code"
        )
        logger.warning(msg=f"{message}: {relay_response.text}")
        raise EdgeOutcomeUnknownError(message=message) from error


def optional_int_header(*, headers: CaseInsensitiveDict[str], name: str) -> int | None:
    value: str | None = headers.get(name)
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        logger.warning(msg=f"header {name} is not a number, it is ignored: {value!r}")
        return None
