from http import HTTPMethod
from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import SecretStr

from redis_enterprise_services.cluster.cluster_client_api_caller import ClusterClientApiCaller
from redis_enterprise_services.cluster.models import ClusterAddress, ClusterTarget
from redis_enterprise_services.cluster_client.client import ClusterClient
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterCall, ClusterResponse
from redis_enterprise_services.exceptions.base import ClusterErrorDetails
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError
from redis_enterprise_services.exceptions.cluster_client import ClusterClientOutcomeUnknownError
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials

TARGET: ClusterTarget = ClusterTarget(
    address=ClusterAddress(network="local", api_url="https://cluster.local:9443"),
    credentials=ClusterCredentials(username="admin", password=SecretStr("secret")),
)


def test_a_cluster_rejection_keeps_the_cluster_status_and_error_code() -> None:
    transport: MagicMock = create_autospec(spec=ClusterClient, instance=True)
    transport.send.return_value = ClusterResponse(
        status_code=409, body={"error_code": "name_already_exists"}, cluster_state_id=None
    )

    with pytest.raises(expected_exception=ClusterRejectedRequestError) as rejection:
        ClusterClientApiCaller(cluster_client=transport).send(
            target=TARGET, call=ClusterCall(method=HTTPMethod.POST, path="/v1/users")
        )

    assert (rejection.value.cluster_status_code, rejection.value.cluster_error_code) == (
        409,
        "name_already_exists",
    )


def test_a_redirect_answer_is_a_cluster_rejection() -> None:
    transport: MagicMock = create_autospec(spec=ClusterClient, instance=True)
    transport.send.return_value = ClusterResponse(status_code=302, body=None, cluster_state_id=None)

    with pytest.raises(expected_exception=ClusterRejectedRequestError):
        ClusterClientApiCaller(cluster_client=transport).send(
            target=TARGET, call=ClusterCall(method=HTTPMethod.POST, path="/v1/users")
        )


def test_the_cluster_body_stays_out_of_the_rejection_message() -> None:
    transport: MagicMock = create_autospec(spec=ClusterClient, instance=True)
    transport.send.return_value = ClusterResponse(
        status_code=400,
        body={"error_code": "invalid_schema", "description": "the-echoed-value"},
        cluster_state_id=None,
    )

    with pytest.raises(expected_exception=ClusterRejectedRequestError) as rejection:
        ClusterClientApiCaller(cluster_client=transport).send(
            target=TARGET, call=ClusterCall(method=HTTPMethod.POST, path="/v1/bdbs")
        )

    assert "the-echoed-value" not in rejection.value.message


def test_an_error_on_the_way_to_the_cluster_names_that_cluster() -> None:
    transport: MagicMock = create_autospec(spec=ClusterClient, instance=True)
    transport.send.side_effect = ClusterClientOutcomeUnknownError(
        message="no answer from the cluster client of local"
    )

    with pytest.raises(expected_exception=ClusterClientOutcomeUnknownError) as failure:
        ClusterClientApiCaller(cluster_client=transport).send(
            target=TARGET, call=ClusterCall(method=HTTPMethod.GET, path="/v1/bdbs")
        )

    assert (failure.value.cluster or ClusterErrorDetails()).url == "https://cluster.local:9443"


def test_a_cluster_refusal_names_the_cluster() -> None:
    transport: MagicMock = create_autospec(spec=ClusterClient, instance=True)
    transport.send.return_value = ClusterResponse(status_code=404, body=None, cluster_state_id=None)

    with pytest.raises(expected_exception=ClusterRejectedRequestError) as failure:
        ClusterClientApiCaller(cluster_client=transport).send(
            target=TARGET, call=ClusterCall(method=HTTPMethod.GET, path="/v1/bdbs/1")
        )

    assert (failure.value.cluster or ClusterErrorDetails()).url == "https://cluster.local:9443"


def test_an_error_that_already_names_its_cluster_keeps_it() -> None:
    transport: MagicMock = create_autospec(spec=ClusterClient, instance=True)
    transport.send.side_effect = ClusterClientOutcomeUnknownError(
        message="no answer", cluster=ClusterErrorDetails(url="https://c2:9443")
    )

    with pytest.raises(expected_exception=ClusterClientOutcomeUnknownError) as failure:
        ClusterClientApiCaller(cluster_client=transport).send(
            target=TARGET, call=ClusterCall(method=HTTPMethod.GET, path="/v1/bdbs")
        )

    assert (failure.value.cluster or ClusterErrorDetails()).url == "https://c2:9443"
