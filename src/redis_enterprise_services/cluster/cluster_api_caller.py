from typing import Protocol

from redis_enterprise_services.cluster.models import ClusterTarget, SuccessfulClusterResponse
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterCall


class ClusterApiCaller(Protocol):
    def send(self, *, target: ClusterTarget, call: ClusterCall) -> SuccessfulClusterResponse: ...
