import io
from datetime import timedelta
from http import HTTPMethod
from unittest.mock import Mock, create_autospec

import pytest
import requests
from pydantic import SecretStr
from urllib3.connection import HTTPConnection
from urllib3.connectionpool import ConnectionPool
from urllib3.exceptions import ConnectTimeoutError, MaxRetryError, NewConnectionError, ProtocolError, SSLError

from redis_enterprise_services.cluster_client.client import ClusterClient
from redis_enterprise_services.config.service.cluster_client_settings import ClusterClientSettings
from redis_enterprise_services.consts.cluster_client import (
    CLUSTER_CLIENT_ERROR_CODE_HEADER,
    CLUSTER_STATUS_CODE_HEADER,
    NETWORK_HEADER,
    RETURNED_CLUSTER_STATE_ID_HEADER,
)
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterRequest, ClusterResponse
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster_client import (
    ClusterClientConnectionFailedError,
    ClusterClientOutcomeUnknownError,
    ClusterClientRejectedRequestError,
    ClusterClientRejectedResponseError,
    ClusterClientTimeoutError,
    ClusterClientUnreachableError,
)
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials

NETWORK: str = "local"
POOL: ConnectionPool = create_autospec(spec=ConnectionPool, instance=True)
CONNECTION: HTTPConnection = create_autospec(spec=HTTPConnection, instance=True)
REQUEST: ClusterRequest = ClusterRequest(
    method=HTTPMethod.GET,
    url="https://cluster.local:9443/v1/bdbs/1",
    credentials=ClusterCredentials(username="admin", password=SecretStr("secret")),
)


@pytest.fixture
def settings() -> ClusterClientSettings:
    return ClusterClientSettings.load()


def cluster_client_response(
    *, status_code: int, headers: dict[str, str], body: bytes = b"{}"
) -> requests.Response:
    response: requests.Response = requests.Response()
    response.status_code = status_code
    response.headers.update(headers)
    response.raw = io.BytesIO(initial_bytes=body)
    return response


def session_answering(*, cluster_client_outcome: requests.Response | requests.RequestException) -> Mock:
    session: Mock = Mock(spec=requests.Session)
    if isinstance(cluster_client_outcome, requests.RequestException):
        session.post.side_effect = cluster_client_outcome
    else:
        session.post.return_value = cluster_client_outcome
    return session


def cluster_client(*, settings: ClusterClientSettings, session: requests.Session) -> ClusterClient:
    return ClusterClient(settings=settings, session=session)


def send_through_cluster_client_answering(
    *, settings: ClusterClientSettings, cluster_client_outcome: requests.Response | requests.RequestException
) -> ClusterResponse:
    return cluster_client(
        settings=settings, session=session_answering(cluster_client_outcome=cluster_client_outcome)
    ).send(network=NETWORK, request=REQUEST)


@pytest.mark.parametrize(argnames="status_code", argvalues=[200, 404])
def test_a_cluster_client_response_without_an_error_code_unwraps_to_the_cluster_response(
    settings: ClusterClientSettings, status_code: int
) -> None:
    cluster_client_response_value: requests.Response = cluster_client_response(
        status_code=status_code, headers={}
    )

    assert (
        send_through_cluster_client_answering(
            settings=settings, cluster_client_outcome=cluster_client_response_value
        ).status_code
        == status_code
    )


@pytest.mark.parametrize(
    argnames=("code", "expected"),
    argvalues=[
        ("invalid_request", ClusterClientRejectedRequestError),
        ("unauthorized", ClusterClientRejectedRequestError),
        ("connection_failed", ClusterClientConnectionFailedError),
        ("timeout", ClusterClientTimeoutError),
        ("response_rejected", ClusterClientRejectedResponseError),
        ("internal_error", ClusterClientOutcomeUnknownError),
    ],
)
def test_a_cluster_client_error_code_maps_to_its_cluster_client_error(
    settings: ClusterClientSettings, code: str, expected: type[RedisEnterpriseServicesError]
) -> None:
    cluster_client_response_value: requests.Response = cluster_client_response(
        status_code=502, headers={CLUSTER_CLIENT_ERROR_CODE_HEADER: code}
    )

    with pytest.raises(expected_exception=expected):
        send_through_cluster_client_answering(
            settings=settings, cluster_client_outcome=cluster_client_response_value
        )


def test_a_body_that_is_not_json_without_a_cluster_client_error_code_is_an_unknown_outcome(
    settings: ClusterClientSettings,
) -> None:
    gateway_page: requests.Response = cluster_client_response(
        status_code=504, headers={}, body=b"<html>timeout</html>"
    )

    with pytest.raises(expected_exception=ClusterClientOutcomeUnknownError):
        send_through_cluster_client_answering(settings=settings, cluster_client_outcome=gateway_page)


def test_a_cluster_state_id_that_is_not_a_number_is_ignored(settings: ClusterClientSettings) -> None:
    headers: dict[str, str] = {RETURNED_CLUSTER_STATE_ID_HEADER: "abc"}
    cluster_client_response_value: requests.Response = cluster_client_response(
        status_code=200, headers=headers
    )

    assert (
        send_through_cluster_client_answering(
            settings=settings, cluster_client_outcome=cluster_client_response_value
        ).cluster_state_id
        is None
    )


def test_a_cluster_client_rejected_response_keeps_the_cluster_status(settings: ClusterClientSettings) -> None:
    headers: dict[str, str] = {
        CLUSTER_CLIENT_ERROR_CODE_HEADER: "response_rejected",
        CLUSTER_STATUS_CODE_HEADER: "201",
    }

    with pytest.raises(expected_exception=ClusterClientRejectedResponseError) as rejected_response:
        send_through_cluster_client_answering(
            settings=settings,
            cluster_client_outcome=cluster_client_response(status_code=502, headers=headers),
        )

    assert rejected_response.value.cluster_status_code == 201


@pytest.mark.parametrize(
    argnames=("error", "expected"),
    argvalues=[
        (
            requests.ConnectionError(
                MaxRetryError(pool=POOL, url="/", reason=NewConnectionError(CONNECTION, "refused"))
            ),
            ClusterClientUnreachableError,
        ),
        (
            requests.ConnectTimeout(
                MaxRetryError(pool=POOL, url="/", reason=ConnectTimeoutError("timed out"))
            ),
            ClusterClientUnreachableError,
        ),
        (
            requests.exceptions.SSLError(
                MaxRetryError(pool=POOL, url="/", reason=SSLError("eof after sending"))
            ),
            ClusterClientOutcomeUnknownError,
        ),
        (requests.ConnectionError(ProtocolError("connection aborted")), ClusterClientOutcomeUnknownError),
        (requests.ReadTimeout("read timed out"), ClusterClientOutcomeUnknownError),
        (requests.exceptions.InvalidHeader("bad header value"), ClusterClientRejectedRequestError),
    ],
)
def test_a_transport_failure_maps_to_unreachable_rejected_or_outcome_unknown(
    settings: ClusterClientSettings,
    error: requests.RequestException,
    expected: type[RedisEnterpriseServicesError],
) -> None:
    with pytest.raises(expected_exception=expected):
        send_through_cluster_client_answering(settings=settings, cluster_client_outcome=error)


def test_every_call_goes_to_the_one_nginx_address_with_the_network_in_a_header(
    settings: ClusterClientSettings,
) -> None:
    session: Mock = session_answering(
        cluster_client_outcome=cluster_client_response(status_code=200, headers={})
    )

    cluster_client(settings=settings, session=session).send(network=NETWORK, request=REQUEST)

    [posted] = session.post.call_args_list
    assert (posted.kwargs["url"], posted.kwargs["headers"].get(NETWORK_HEADER)) == (
        settings.url,
        NETWORK,
    )


def test_the_cluster_client_body_stays_out_of_the_error_message(settings: ClusterClientSettings) -> None:
    rejected: requests.Response = cluster_client_response(
        status_code=502,
        headers={CLUSTER_CLIENT_ERROR_CODE_HEADER: "response_rejected"},
        body=b'{"error": "response_rejected", "reason": ["the-cluster-client-explanation"]}',
    )

    with pytest.raises(expected_exception=ClusterClientRejectedResponseError) as error:
        send_through_cluster_client_answering(settings=settings, cluster_client_outcome=rejected)

    assert "the-cluster-client-explanation" not in error.value.message


@pytest.mark.parametrize(
    argnames=("request_options", "expected_optional_headers"),
    argvalues=[
        ({}, {}),
        (
            {"cluster_state_id": 0, "crdb_task_id": "task-1", "result_ttl": timedelta(seconds=3600)},
            {
                "x-target-cluster-state-id": "0",
                "x-target-x-task-id": "task-1",
                "x-target-x-result-ttl": "3600",
            },
        ),
    ],
)
def test_the_cluster_client_gets_every_set_header_and_no_unset_one(
    settings: ClusterClientSettings,
    request_options: dict[str, object],
    expected_optional_headers: dict[str, str],
) -> None:
    session: Mock = session_answering(
        cluster_client_outcome=cluster_client_response(status_code=200, headers={})
    )

    cluster_client(settings=settings, session=session).send(
        network=NETWORK, request=REQUEST.model_copy(update=request_options)
    )

    [posted] = session.post.call_args_list
    assert posted.kwargs["headers"] == {
        "x-network": NETWORK,
        "x-edge-method": "GET",
        "x-edge-url": REQUEST.url,
        "x-target-authorization": "Basic YWRtaW46c2VjcmV0",
        "x-target-content-type": "application/json",
        **expected_optional_headers,
    }
