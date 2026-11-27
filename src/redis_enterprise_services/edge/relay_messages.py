import base64
import json
import logging

import requests
from pydantic import JsonValue
from requests.structures import CaseInsensitiveDict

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
REQUEST_CONTENT_TYPE: str = "application/json"

NETWORK_HEADER: str = "x-network"
CLUSTER_METHOD_HEADER: str = "x-edge-method"
CLUSTER_URL_HEADER: str = "x-edge-url"
CLUSTER_AUTHORIZATION_HEADER: str = "x-target-authorization"
CONTENT_TYPE_HEADER: str = "x-target-content-type"
CLUSTER_STATE_ID_HEADER: str = "x-target-cluster-state-id"
CRDB_TASK_ID_HEADER: str = "x-target-x-task-id"
RESULT_TTL_HEADER: str = "x-target-x-result-ttl"
EDGE_ERROR_CODE_HEADER: str = "x-edge-error"
CLUSTER_STATUS_CODE_HEADER: str = "x-edge-target-status"
RETURNED_CLUSTER_STATE_ID_HEADER: str = "cluster-state-id"

EDGE_ERROR_TYPE_BY_CODE: dict[str, type[RedisEnterpriseServicesError]] = {
    "invalid_request": EdgeRejectedRequestError,
    "unauthorized": EdgeRejectedRequestError,
    "connection_failed": EdgeConnectionFailedError,
    "response_rejected": EdgeRejectedResponseError,
}


def relay_headers(*, request: ClusterRequest, network: str) -> dict[str, str]:
    optional: dict[str, object] = {
        CLUSTER_STATE_ID_HEADER: request.cluster_state_id,
        CRDB_TASK_ID_HEADER: request.crdb_task_id,
        RESULT_TTL_HEADER: None if request.result_ttl is None else int(request.result_ttl.total_seconds()),
    }
    return {
        NETWORK_HEADER: network,
        CLUSTER_METHOD_HEADER: request.method,
        CLUSTER_URL_HEADER: request.url,
        CLUSTER_AUTHORIZATION_HEADER: basic_authorization(
            username=request.credentials.username, password=request.credentials.password.get_secret_value()
        ),
        CONTENT_TYPE_HEADER: REQUEST_CONTENT_TYPE,
    } | {name: str(value) for name, value in optional.items() if value is not None}


def basic_authorization(*, username: str, password: str) -> str:
    token: str = base64.b64encode(f"{username}:{password}".encode(TEXT_ENCODING)).decode(TEXT_ENCODING)
    return f"Basic {token}"


def encoded_json_body(*, body: JsonValue | None) -> bytes | None:
    return None if body is None else json.dumps(obj=body).encode(TEXT_ENCODING)


def unwrap_cluster_response(*, relay_response: requests.Response) -> ClusterResponse:
    edge_error_code: str | None = relay_response.headers.get(EDGE_ERROR_CODE_HEADER)
    if edge_error_code is not None:
        error: RedisEnterpriseServicesError = edge_error(
            edge_error_code=edge_error_code, relay_response=relay_response
        )
        logger.warning(msg=f"{error.message}: {relay_response.text}")
        raise error
    return ClusterResponse(
        status_code=relay_response.status_code,
        body=decoded_body(relay_response=relay_response),
        cluster_state_id=optional_int_header(
            headers=relay_response.headers, name=RETURNED_CLUSTER_STATE_ID_HEADER
        ),
    )


def edge_error(*, edge_error_code: str, relay_response: requests.Response) -> RedisEnterpriseServicesError:
    message: str = f"the relay answered {relay_response.status_code} {edge_error_code}"
    error_type: type[RedisEnterpriseServicesError] = EDGE_ERROR_TYPE_BY_CODE.get(
        edge_error_code, EdgeOutcomeUnknownError
    )
    if error_type is EdgeRejectedResponseError:
        cluster_status_code: int | None = optional_int_header(
            headers=relay_response.headers, name=CLUSTER_STATUS_CODE_HEADER
        )
        return EdgeRejectedResponseError(
            message=f"{message} (cluster status {cluster_status_code})",
            cluster_status_code=cluster_status_code,
        )
    return error_type(message=message)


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
