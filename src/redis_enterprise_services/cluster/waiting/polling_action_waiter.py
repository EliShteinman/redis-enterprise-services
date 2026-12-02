from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.waiting.status_polling import StatusPolling
from redis_enterprise_services.cluster.waiting.watched_action import WatchedAction
from redis_enterprise_services.config.redis_api.redis_api_settings import ActionSettings


class PollingActionWaiter:
    def __init__(self, *, status_polling: StatusPolling, settings: ActionSettings) -> None:
        self._status_polling: StatusPolling = status_polling
        self._settings: ActionSettings = settings

    def wait_until_completed(self, *, connection: ClusterConnection, action_uid: str | None) -> None:
        if action_uid is None:
            return
        self._status_polling.wait_for(
            watched=WatchedAction(connection=connection, action_uid=action_uid, wait=self._settings.wait)
        )
