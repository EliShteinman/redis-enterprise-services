from http import HTTPMethod

from pydantic import JsonValue

from redis_enterprise_services.cluster.edge_cluster_api_caller import EdgeClusterApiCaller
from redis_enterprise_services.cluster.models import ClusterAddress, ClusterTarget, SuccessfulClusterResponse


class ClusterConnection:
    def __init__(self, *, target: ClusterTarget, cluster_api_caller: EdgeClusterApiCaller) -> None:
        self._target: ClusterTarget = target
        self._cluster_api_caller: EdgeClusterApiCaller = cluster_api_caller

    @property
    def address(self) -> ClusterAddress:
        return self._target.address

    def send(
        self,
        *,
        method: HTTPMethod,
        path: str,
        query_string: str | None = None,
        body: JsonValue | None = None,
        cluster_state_id: int | None = None,
    ) -> SuccessfulClusterResponse:
        return self._cluster_api_caller.send(
            target=self._target,
            method=method,
            path=path,
            query_string=query_string,
            body=body,
            cluster_state_id=cluster_state_id,
        )
