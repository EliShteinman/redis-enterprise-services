from pydantic import JsonValue

from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.waiting.status_polling import StatusPolling
from redis_enterprise_services.cluster.waiting.watched_crdb_task import WatchedCrdbTask, read_crdb_task
from redis_enterprise_services.config.redis_api.redis_api_settings import CrdbTaskSettings
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError, with_cluster_url


class CrdbTaskWaiter:
    def __init__(self, *, status_polling: StatusPolling, settings: CrdbTaskSettings) -> None:
        self._status_polling: StatusPolling = status_polling
        self._settings: CrdbTaskSettings = settings

    def wait_until_finished(self, *, connection: ClusterConnection, task_id: str) -> JsonValue:
        try:
            return self._status_polling.wait_for(
                watched=WatchedCrdbTask(connection=connection, task_id=task_id, wait=self._settings.wait)
            )
        except RedisEnterpriseServicesError as error:
            with_cluster_url(error=error, cluster_url=connection.api_url)
            raise

    def read_task(self, *, connection: ClusterConnection, task_id: str) -> JsonValue:
        return read_crdb_task(connection=connection, task_id=task_id)
