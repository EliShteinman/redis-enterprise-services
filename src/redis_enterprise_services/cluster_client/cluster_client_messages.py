import base64
import json
import logging

import requests
from pydantic import JsonValue
from requests.structures import CaseInsensitiveDict

from redis_enterprise_services.consts.cluster_client import (
    CLUSTER_CLIENT_ERROR_CODE_HEADER,
    CLUSTER_STATUS_CODE_HEADER,
    CONNECTION_FAILED_CODE,
    INVALID_REQUEST_CODE,
    RESPONSE_REJECTED_CODE,
    RETURNED_CLUSTER_STATE_ID_HEADER,
    TIMEOUT_CODE,
    UNAUTHORIZED_CODE,
)
from redis_enterprise_services.dtos.cluster.cluster_client_request_headers import ClusterClientRequestHeaders
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterRequest, ClusterResponse
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster_client import (
    ClusterClientConnectionFailedError,
    ClusterClientOutcomeUnknownError,
    ClusterClientRejectedRequestError,
    ClusterClientRejectedResponseError,
    ClusterClientTimeoutError,
)

logger: logging.Logger = logging.getLogger(name=__name__)

TEXT_ENCODING: str = "utf-8"
CLUSTER_CLIENT_ERROR_TYPE_BY_CODE: dict[str, type[RedisEnterpriseServicesError]] = {
    INVALID_REQUEST_CODE: ClusterClientRejectedRequestError,
    UNAUTHORIZED_CODE: ClusterClientRejectedRequestError,
    CONNECTION_FAILED_CODE: ClusterClientConnectionFailedError,
    TIMEOUT_CODE: ClusterClientTimeoutError,
    RESPONSE_REJECTED_CODE: ClusterClientRejectedResponseError,
}


def cluster_client_headers(*, request: ClusterRequest, network: str) -> dict[str, str]:
    sent: dict[str, JsonValue] = cluster_client_request_headers(request=request, network=network).model_dump(
        mode="json", by_alias=True, exclude_none=True
    )
    return {name: str(value) for name, value in sent.items()}


def cluster_client_request_headers(*, request: ClusterRequest, network: str) -> ClusterClientRequestHeaders:
    return ClusterClientRequestHeaders(
        network=network,
        cluster_method=request.method,
        cluster_url=request.url,
        cluster_authorization=basic_authorization(
            username=request.credentials.username, password=request.credentials.password.get_secret_value()
        ),
        cluster_state_id=request.cluster_state_id,
        crdb_task_id=request.crdb_task_id,
        result_ttl_seconds=int(request.result_ttl.total_seconds())
        if request.result_ttl is not None
        else None,
    )


def basic_authorization(*, username: str, password: str) -> str:
    token: str = base64.b64encode(f"{username}:{password}".encode(TEXT_ENCODING)).decode(TEXT_ENCODING)
    return f"Basic {token}"


def encoded_json_body(*, body: JsonValue | None) -> bytes | None:
    return json.dumps(obj=body).encode(TEXT_ENCODING) if body is not None else None


def unwrap_cluster_response(*, cluster_client_response: requests.Response) -> ClusterResponse:
    cluster_client_error_code: str | None = cluster_client_response.headers.get(
        CLUSTER_CLIENT_ERROR_CODE_HEADER
    )
    if cluster_client_error_code is not None:
        error: RedisEnterpriseServicesError = cluster_client_error(
            cluster_client_error_code=cluster_client_error_code,
            cluster_client_response=cluster_client_response,
        )
        logger.warning(msg=f"{error.message}: {cluster_client_response.text}")
        raise error
    return ClusterResponse(
        status_code=cluster_client_response.status_code,
        body=decoded_body(cluster_client_response=cluster_client_response),
        cluster_state_id=optional_int_header(
            headers=cluster_client_response.headers, name=RETURNED_CLUSTER_STATE_ID_HEADER
        ),
    )


def cluster_client_error(
    *, cluster_client_error_code: str, cluster_client_response: requests.Response
) -> RedisEnterpriseServicesError:
    message: str = (
        f"the cluster client answered {cluster_client_response.status_code} {cluster_client_error_code}"
    )
    error_type: type[RedisEnterpriseServicesError] = cluster_client_error_type_of(
        cluster_client_error_code=cluster_client_error_code
    )
    if error_type is ClusterClientRejectedResponseError:
        cluster_status_code: int | None = optional_int_header(
            headers=cluster_client_response.headers, name=CLUSTER_STATUS_CODE_HEADER
        )
        return ClusterClientRejectedResponseError(
            message=f"{message} (cluster status {cluster_status_code})",
            cluster_status_code=cluster_status_code,
        )
    return error_type(message=message)


def cluster_client_error_type_of(*, cluster_client_error_code: str) -> type[RedisEnterpriseServicesError]:
    return CLUSTER_CLIENT_ERROR_TYPE_BY_CODE.get(cluster_client_error_code, ClusterClientOutcomeUnknownError)


def decoded_body(*, cluster_client_response: requests.Response) -> JsonValue | None:
    try:
        return cluster_client_response.json() if cluster_client_response.content else None
    except requests.JSONDecodeError as error:
        message: str = (
            f"answered {cluster_client_response.status_code} with a body that is not JSON"
            " and no cluster client error code"
        )
        logger.warning(msg=f"{message}: {cluster_client_response.text}")
        raise ClusterClientOutcomeUnknownError(message=message) from error


def optional_int_header(*, headers: CaseInsensitiveDict[str], name: str) -> int | None:
    try:
        value: str | None = headers.get(name)
        return int(value) if value else None
    except ValueError:
        logger.warning(msg=f"header {name} is not a number, it is ignored: {headers.get(name)!r}")
        return None
