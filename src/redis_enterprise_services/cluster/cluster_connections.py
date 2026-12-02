import logging

from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.edge_cluster_api_caller import EdgeClusterApiCaller
from redis_enterprise_services.cluster.models import ClusterAddress, ClusterTarget
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials

logger: logging.Logger = logging.getLogger(name=__name__)


class ClusterConnections:
    def __init__(
        self,
        *,
        credentials_by_api_url: dict[str, ClusterCredentials],
        cluster_api_caller: EdgeClusterApiCaller,
    ) -> None:
        self._credentials_by_api_url: dict[str, ClusterCredentials] = credentials_by_api_url
        self._cluster_api_caller: EdgeClusterApiCaller = cluster_api_caller

    def open(self, *, address: ClusterAddress) -> ClusterConnection:
        return ClusterConnection(
            target=self._target_for(address=address), cluster_api_caller=self._cluster_api_caller
        )

    def _target_for(self, *, address: ClusterAddress) -> ClusterTarget:
        credentials: ClusterCredentials | None = self._credentials_by_api_url.get(address.api_url)
        if credentials is None:
            message: str = f"cluster {address.api_url} is not in the cluster file, so it has no credentials"
            logger.error(msg=message)
            raise ConfigurationError(message=message)
        return ClusterTarget(address=address, credentials=credentials)
