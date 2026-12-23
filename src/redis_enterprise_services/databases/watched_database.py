from redis_enterprise_services.config.redis_api.redis_api_settings import WaitSettings
from redis_enterprise_services.consts.databases import DATABASE_ACTIVE_STATUS, DATABASE_CREATION_FAILED_STATUS
from redis_enterprise_services.databases.rest_database_fields_repository import RestDatabaseFieldsRepository
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.exceptions.cluster import (
    DatabaseActivationTimeoutError,
    DatabaseCreationFailedError,
    UnreadableClusterResponseError,
)


class WatchedDatabase:
    def __init__(
        self,
        *,
        fields_reader: RestDatabaseFieldsRepository,
        uid: int,
        wait: WaitSettings,
    ) -> None:
        self._fields_reader: RestDatabaseFieldsRepository = fields_reader
        self._uid: int = uid
        self.wait: WaitSettings = wait
        self.subject: str = database_subject(uid=uid)
        self.done_status: str = DATABASE_ACTIVE_STATUS
        self.failed_statuses: frozenset[str] = frozenset({DATABASE_CREATION_FAILED_STATUS})

    def read(self) -> DatabaseFieldsSnapshot:
        return self._fields_reader.read(uid=self._uid)

    def status_of(self, *, answer: DatabaseFieldsSnapshot) -> str:
        if not answer.values.status:
            raise UnreadableClusterResponseError(message=f"{self.subject} answered without a status")
        return answer.values.status

    def failure_error(self, *, status: str, last_read: DatabaseFieldsSnapshot) -> DatabaseCreationFailedError:
        return DatabaseCreationFailedError(message=f"{self.subject} is {status}")

    def timeout_error(self) -> DatabaseActivationTimeoutError:
        return DatabaseActivationTimeoutError(
            message=f"{self.subject} is not {DATABASE_ACTIVE_STATUS} after {self.wait.timeout}"
        )


def database_subject(*, uid: int) -> str:
    return f"database {uid}"
