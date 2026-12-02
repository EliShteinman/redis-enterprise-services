from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.cluster_connections import ClusterConnections
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.databases.rest_database_fields_repository import RestDatabaseFieldsRepository
from redis_enterprise_services.resources.models import NamedSpec
from redis_enterprise_services.resources.resource_kind import ResourceKind
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository


class ClusterResources:
    def __init__(self, *, connection: ClusterConnection) -> None:
        self.connection: ClusterConnection = connection

    def of_kind[TSpec: NamedSpec](self, *, kind: ResourceKind[TSpec]) -> RestResourceRepository[TSpec]:
        return RestResourceRepository(connection=self.connection, kind=kind)

    def database_fields(self) -> RestDatabaseFieldsRepository:
        return RestDatabaseFieldsRepository(connection=self.connection)


class ClusterResourcesOpener:
    def __init__(self, *, connections: ClusterConnections) -> None:
        self._connections: ClusterConnections = connections

    def open(self, *, address: ClusterAddress) -> ClusterResources:
        return ClusterResources(connection=self._connections.open(address=address))
