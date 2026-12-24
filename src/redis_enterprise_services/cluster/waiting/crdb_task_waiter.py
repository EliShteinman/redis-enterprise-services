from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.waiting.status_polling import StatusPolling
from redis_enterprise_services.cluster.waiting.watched_crdb_task import (
    WatchedCrdbTask,
    read_crdb_task,
)
from redis_enterprise_services.config.redis_api.redis_api_settings import CrdbTaskSettings
from redis_enterprise_services.dtos.cluster.crdb_task import CrdbTask
from redis_enterprise_services.exceptions.base import (
    RedisEnterpriseServicesError,
    add_cluster_url_unless_known,
)


class CrdbTaskWaiter:
    def __init__(self, *, status_polling: StatusPolling, settings: CrdbTaskSettings) -> None:
        self._status_polling: StatusPolling = status_polling
        self._settings: CrdbTaskSettings = settings

    def wait_until_finished(self, *, connection: ClusterConnection, task_id: str) -> CrdbTask:
        watched: WatchedCrdbTask = WatchedCrdbTask(
            connection=connection, task_id=task_id, wait=self._settings.wait
        )
        try:
            return self._status_polling.wait_for(watched=watched)
        except RedisEnterpriseServicesError as error:
            add_cluster_url_unless_known(error=error, cluster_url=connection.api_url)
            raise

    def read_task(self, *, connection: ClusterConnection, task_id: str) -> CrdbTask:
        return read_crdb_task(connection=connection, task_id=task_id)
