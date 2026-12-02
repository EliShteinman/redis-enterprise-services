from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.config.redis_api.redis_api_settings import CrdbTaskSettings
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.resources.creation_body_builder import CreationBodyBuilder


class CrdbRepositories:
    def __init__(
        self, *, database_body_builder: CreationBodyBuilder[DatabaseToCreate], task_settings: CrdbTaskSettings
    ) -> None:
        self._database_body_builder: CreationBodyBuilder[DatabaseToCreate] = database_body_builder
        self._task_settings: CrdbTaskSettings = task_settings

    def on(self, *, connection: ClusterConnection) -> RestCrdbRepository:
        return RestCrdbRepository(
            connection=connection,
            database_body_builder=self._database_body_builder,
            task_settings=self._task_settings,
        )
