from http import HTTPMethod
from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import SecretStr

from redis_enterprise_services.cluster.cluster_connections import ClusterConnections
from redis_enterprise_services.cluster.edge_cluster_api_caller import EdgeClusterApiCaller
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterCall
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials

C1_ADMIN: ClusterCredentials = ClusterCredentials(username="c1-admin", password=SecretStr("c1-secret"))
C2_ADMIN: ClusterCredentials = ClusterCredentials(username="c2-admin", password=SecretStr("c2-secret"))
CLUSTER_1: ClusterAddress = ClusterAddress(network="net-a", api_url="https://c1:9443")
CLUSTER_2: ClusterAddress = ClusterAddress(network="net-a", api_url="https://c2:9443")


@pytest.fixture
def caller() -> MagicMock:
    return create_autospec(spec=EdgeClusterApiCaller, instance=True)


@pytest.fixture
def connections(caller: MagicMock) -> ClusterConnections:
    return ClusterConnections(
        credentials_by_api_url={CLUSTER_1.api_url: C1_ADMIN, CLUSTER_2.api_url: C2_ADMIN},
        cluster_api_caller=caller,
    )


def test_every_cluster_is_called_with_its_own_credentials(
    connections: ClusterConnections, caller: MagicMock
) -> None:
    for address in (CLUSTER_1, CLUSTER_2):
        connections.open(address=address).send(call=ClusterCall(method=HTTPMethod.GET, path="/v1/bdbs"))

    assert [call.kwargs["target"].credentials for call in caller.send.call_args_list] == [C1_ADMIN, C2_ADMIN]


def test_a_cluster_that_is_not_in_the_cluster_file_is_refused(connections: ClusterConnections) -> None:
    with pytest.raises(expected_exception=ConfigurationError):
        connections.open(address=ClusterAddress(network="net-a", api_url="https://c3:9443"))
