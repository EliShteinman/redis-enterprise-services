from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import SecretStr

from redis_enterprise_services.cluster.edge_cluster_api_caller import EdgeClusterApiCaller
from redis_enterprise_services.cluster.models import ClusterTarget
from redis_enterprise_services.config.service_config import ServiceConfig
from redis_enterprise_services.configured_cluster import ClusterCredentials
from redis_enterprise_services.edge.client import EdgeClient
from redis_enterprise_services.edge.models import ClusterResponse
from redis_enterprise_services.enums.cluster import HttpMethod
from redis_enterprise_services.exceptions.base import ClusterErrorDetails, with_cluster_url
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError
from redis_enterprise_services.exceptions.edge import EdgeOutcomeUnknownError

TARGET: ClusterTarget = ClusterTarget(
    network="local",
    api_url="https://cluster.local:9443",
    credentials=ClusterCredentials(username="admin", password=SecretStr("secret")),
)


def test_a_cluster_rejection_keeps_the_cluster_status_and_error_code(service_config: ServiceConfig) -> None:
    transport: MagicMock = create_autospec(spec=EdgeClient, instance=True)
    transport.send.return_value = ClusterResponse(
        status_code=409, body={"error_code": "name_already_exists"}, cluster_state_id=None
    )

    with pytest.raises(expected_exception=ClusterRejectedRequestError) as rejection:
        EdgeClusterApiCaller(edge_client=transport, cluster_api=service_config.cluster_api).send(
            target=TARGET, method=HttpMethod.POST, path="/v1/users"
        )

    assert (rejection.value.cluster_status_code, rejection.value.cluster_error_code) == (
        409,
        "name_already_exists",
    )


def test_a_redirect_answer_is_a_cluster_rejection(service_config: ServiceConfig) -> None:
    transport: MagicMock = create_autospec(spec=EdgeClient, instance=True)
    transport.send.return_value = ClusterResponse(status_code=302, body=None, cluster_state_id=None)

    with pytest.raises(expected_exception=ClusterRejectedRequestError):
        EdgeClusterApiCaller(edge_client=transport, cluster_api=service_config.cluster_api).send(
            target=TARGET, method=HttpMethod.POST, path="/v1/users"
        )


def test_the_cluster_body_stays_out_of_the_rejection_message(service_config: ServiceConfig) -> None:
    transport: MagicMock = create_autospec(spec=EdgeClient, instance=True)
    transport.send.return_value = ClusterResponse(
        status_code=400,
        body={"error_code": "invalid_schema", "description": "the-echoed-value"},
        cluster_state_id=None,
    )

    with pytest.raises(expected_exception=ClusterRejectedRequestError) as rejection:
        EdgeClusterApiCaller(edge_client=transport, cluster_api=service_config.cluster_api).send(
            target=TARGET, method=HttpMethod.POST, path="/v1/bdbs"
        )

    assert "the-echoed-value" not in rejection.value.message


def test_an_error_on_the_way_to_the_cluster_names_that_cluster(service_config: ServiceConfig) -> None:
    transport: MagicMock = create_autospec(spec=EdgeClient, instance=True)
    transport.send.side_effect = EdgeOutcomeUnknownError(message="no answer from the relay of local")

    with pytest.raises(expected_exception=EdgeOutcomeUnknownError) as failure:
        EdgeClusterApiCaller(edge_client=transport, cluster_api=service_config.cluster_api).send(
            target=TARGET, method=HttpMethod.GET, path="/v1/bdbs"
        )

    assert (failure.value.cluster or ClusterErrorDetails()).url == "https://cluster.local:9443"


def test_a_cluster_refusal_names_the_cluster(service_config: ServiceConfig) -> None:
    transport: MagicMock = create_autospec(spec=EdgeClient, instance=True)
    transport.send.return_value = ClusterResponse(status_code=404, body=None, cluster_state_id=None)

    with pytest.raises(expected_exception=ClusterRejectedRequestError) as failure:
        EdgeClusterApiCaller(edge_client=transport, cluster_api=service_config.cluster_api).send(
            target=TARGET, method=HttpMethod.GET, path="/v1/bdbs/1"
        )

    assert (failure.value.cluster or ClusterErrorDetails()).url == "https://cluster.local:9443"


def test_an_error_that_already_names_its_cluster_keeps_it(service_config: ServiceConfig) -> None:
    error: EdgeOutcomeUnknownError = EdgeOutcomeUnknownError(
        message="m", cluster=ClusterErrorDetails(url="https://c2:9443")
    )

    assert (
        with_cluster_url(error=error, cluster_url="https://c1:9443").cluster or ClusterErrorDetails()
    ).url == ("https://c2:9443")
