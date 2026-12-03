import logging
from http import HTTPMethod

from pydantic import JsonValue

from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.config.redis_api.redis_api_settings import WaitSettings
from redis_enterprise_services.consts.actions import (
    ACTION_COMPLETED_STATUS,
    ACTION_FAILED_STATUSES,
    ACTION_ITEM_PATH,
)
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterCall
from redis_enterprise_services.exceptions.cluster import ClusterActionFailedError, ClusterActionTimeoutError

logger: logging.Logger = logging.getLogger(name=__name__)


class WatchedAction:
    def __init__(
        self,
        *,
        connection: ClusterConnection,
        action_uid: str,
        wait: WaitSettings,
    ) -> None:
        self._connection: ClusterConnection = connection
        self._action_uid: str = action_uid
        self.wait: WaitSettings = wait
        self.subject: str = f"action {action_uid}"
        self.done_status: str = ACTION_COMPLETED_STATUS
        self.failed_statuses: frozenset[str] = ACTION_FAILED_STATUSES

    def read(self) -> JsonValue:
        return self._connection.send(
            call=ClusterCall(method=HTTPMethod.GET, path=ACTION_ITEM_PATH.format(uid=self._action_uid))
        ).body

    def fields_of(self, answer: JsonValue) -> JsonValue:
        return answer

    def failure_error(self, *, status: str, last_read: JsonValue) -> ClusterActionFailedError:
        logger.warning(msg=f"the body of failed {self.subject}: {last_read}")
        return ClusterActionFailedError(message=f"{self.subject} ended as {status}")

    def timeout_error(self) -> ClusterActionTimeoutError:
        return ClusterActionTimeoutError(message=f"{self.subject} did not complete in {self.wait.timeout}")
