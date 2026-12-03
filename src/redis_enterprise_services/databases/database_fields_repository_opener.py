from redis_enterprise_services.cluster.cluster_connections import ClusterConnections
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.databases.rest_database_fields_repository import RestDatabaseFieldsRepository


class DatabaseFieldsRepositoryOpener:
    def __init__(self, *, connections: ClusterConnections) -> None:
        self._connections: ClusterConnections = connections

    def open(self, *, address: ClusterAddress) -> RestDatabaseFieldsRepository:
        return RestDatabaseFieldsRepository(connection=self._connections.open(address=address))
