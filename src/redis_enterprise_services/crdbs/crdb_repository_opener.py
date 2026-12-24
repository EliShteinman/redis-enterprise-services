from redis_enterprise_services.cluster.cluster_connections import ClusterConnections
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.config.redis_api.redis_api_settings import CrdbTaskSettings
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.resources.creation_body_builder import CreationBodyBuilder


class CrdbRepositoryOpener:
    def __init__(
        self,
        *,
        connections: ClusterConnections,
        database_body_builder: CreationBodyBuilder[DatabaseToCreate],
        task_settings: CrdbTaskSettings,
    ) -> None:
        self._connections: ClusterConnections = connections
        self._database_body_builder: CreationBodyBuilder[DatabaseToCreate] = database_body_builder
        self._task_settings: CrdbTaskSettings = task_settings

    def open(self, *, address: ClusterAddress) -> RestCrdbRepository:
        return RestCrdbRepository(
            connection=self._connections.open(address=address),
            connections=self._connections,
            database_body_builder=self._database_body_builder,
            task_settings=self._task_settings,
        )
