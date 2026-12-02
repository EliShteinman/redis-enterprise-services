from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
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
        read_again_polling: ReadAgainPolling,
        status_polling: StatusPolling,
        settings: DatabaseSettings,
    ) -> None:
        self._read_again_polling: ReadAgainPolling = read_again_polling
        self._status_polling: StatusPolling = status_polling
        self._settings: DatabaseSettings = settings

    def wait_until_active(self, *, connection: ClusterConnection, uid: int) -> DatabaseFieldsSnapshot:
        return self._status_polling.wait_for(
            watched=WatchedDatabase(
                fields_reader=RestDatabaseFieldsRepository(connection=connection),
                uid=uid,
                wait=self._settings.wait,
            )
        )

    def wait_for_pending_creation(self, *, connection: ClusterConnection, resource: CreatedResource) -> None:
        self.wait_until_active(connection=connection, uid=resource.uid)

    def wait_for_pending_deletion(
        self, *, connection: ClusterConnection, uid: int, action_uid: str | None
    ) -> None:
        fields_reader: RestDatabaseFieldsRepository = RestDatabaseFieldsRepository(connection=connection)
        if self._read_again_polling.poll_until(
            is_done=lambda: is_deleted(fields_reader=fields_reader, uid=uid),
            wait=self._settings.wait,
            subject=database_subject(uid=uid),
        ):
            return
        raise DatabaseDeletionTimeoutError(
            message=f"database {uid} still exists after {self._settings.wait.timeout}"
        )


def is_deleted(*, fields_reader: RestDatabaseFieldsRepository, uid: int) -> bool:
    try:
        fields_reader.read(uid=uid)
    except ClusterRejectedRequestError as error:
        if is_not_found(error=error):
            return True
        raise
    return False
