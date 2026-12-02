from redis_enterprise_services.cluster.models import ClusterTarget
from redis_enterprise_services.cluster.rejection_kind import is_not_found
from redis_enterprise_services.cluster.waiting.read_again_polling import ReadAgainPolling
from redis_enterprise_services.cluster.waiting.status_polling import StatusPolling
from redis_enterprise_services.config.redis_api.redis_api_settings import DatabaseSettings
from redis_enterprise_services.databases.rest_database_fields_repository import RestDatabaseFieldsRepository
from redis_enterprise_services.databases.watched_database import WatchedDatabase, database_subject
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.exceptions.cluster import (
    ClusterRejectedRequestError,
    DatabaseDeletionTimeoutError,
)
from redis_enterprise_services.resources.resource_completion_waiter import ResourceCompletionWaiter


class PollingDatabaseWaiter(ResourceCompletionWaiter):
    def __init__(
        self,
        *,
        fields_reader: RestDatabaseFieldsRepository,
        read_again_polling: ReadAgainPolling,
        status_polling: StatusPolling,
        settings: DatabaseSettings,
    ) -> None:
        self._fields_reader: RestDatabaseFieldsRepository = fields_reader
        self._read_again_polling: ReadAgainPolling = read_again_polling
        self._status_polling: StatusPolling = status_polling
        self._settings: DatabaseSettings = settings

    def wait_until_active(self, *, target: ClusterTarget, uid: int) -> DatabaseFieldsSnapshot:
        return self._status_polling.wait_for(
            watched=WatchedDatabase(
                fields_reader=self._fields_reader, target=target, uid=uid, wait=self._settings.wait
            )
        )

    def wait_for_pending_creation(self, *, target: ClusterTarget, resource: CreatedResource) -> None:
        self.wait_until_active(target=target, uid=resource.uid)

    def wait_for_pending_deletion(self, *, target: ClusterTarget, uid: int, action_uid: str | None) -> None:
        if self._read_again_polling.poll_until(
            is_done=lambda: self._read_whether_deleted(target=target, uid=uid),
            wait=self._settings.wait,
            subject=database_subject(uid=uid),
        ):
            return
        raise DatabaseDeletionTimeoutError(
            message=f"database {uid} still exists after {self._settings.wait.timeout}"
        )

    def _read_whether_deleted(self, *, target: ClusterTarget, uid: int) -> bool:
        try:
            self._fields_reader.read(target=target, uid=uid)
        except ClusterRejectedRequestError as error:
            if is_not_found(error=error):
                return True
            raise
        return False
