from redis_enterprise_services.cluster.cluster_connections import ClusterConnections
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.resources.models import NamedSpec
from redis_enterprise_services.resources.resource_kind import ResourceKind
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository


class ResourceRepositoryOpener[TSpec: NamedSpec]:
    def __init__(self, *, connections: ClusterConnections, kind: ResourceKind[TSpec]) -> None:
        self._connections: ClusterConnections = connections
        self._kind: ResourceKind[TSpec] = kind

    def open(self, *, address: ClusterAddress) -> RestResourceRepository[TSpec]:
        return RestResourceRepository(connection=self._connections.open(address=address), kind=self._kind)
