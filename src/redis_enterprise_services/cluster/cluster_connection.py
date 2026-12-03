from redis_enterprise_services.cluster.edge_cluster_api_caller import EdgeClusterApiCaller
from redis_enterprise_services.cluster.models import ClusterTarget, SuccessfulClusterResponse
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterCall


class ClusterConnection:
    def __init__(self, *, target: ClusterTarget, cluster_api_caller: EdgeClusterApiCaller) -> None:
        self._target: ClusterTarget = target
        self._cluster_api_caller: EdgeClusterApiCaller = cluster_api_caller

    @property
    def target(self) -> ClusterTarget:
        return self._target

    @property
    def api_url(self) -> str:
        return self._target.address.api_url

    def send(self, *, call: ClusterCall) -> SuccessfulClusterResponse:
        return self._cluster_api_caller.send(target=self._target, call=call)
