from http import HTTPMethod

from pydantic import JsonValue, TypeAdapter

from redis_enterprise_services.cluster.bodies import parse_cluster_body
from redis_enterprise_services.cluster.cluster_connections import ClusterConnections
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.consts.cluster_api import NODES_PATH
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterCall
from redis_enterprise_services.dtos.cluster.cluster_node import ClusterNode

CLUSTER_NODES_ADAPTER: TypeAdapter[list[ClusterNode]] = TypeAdapter(type=list[ClusterNode])


class SupportedVersionsReader:
    def __init__(self, *, connections: ClusterConnections) -> None:
        self._connections: ClusterConnections = connections

    def is_supported_on_every_node(self, *, address: ClusterAddress, version: str) -> bool:
        return all(supports(node=node, version=version) for node in self._nodes_of(address=address))

    def _nodes_of(self, *, address: ClusterAddress) -> list[ClusterNode]:
        body: JsonValue = (
            self._connections.open(address=address)
            .send(call=ClusterCall(method=HTTPMethod.GET, path=NODES_PATH))
            .body
        )
        return parse_cluster_body(
            body=body,
            adapter=CLUSTER_NODES_ADAPTER,
            message_prefix="the cluster answered with unreadable nodes",
        )


def supports(*, node: ClusterNode, version: str) -> bool:
    return version in [supported.redis_version for supported in node.supported_database_versions]
