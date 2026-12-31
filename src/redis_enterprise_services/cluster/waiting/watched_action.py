import logging
from http import HTTPMethod

from pydantic import JsonValue, TypeAdapter

from redis_enterprise_services.cluster.bodies import parse_cluster_body
from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.config.redis_api.redis_api_settings import WaitSettings
from redis_enterprise_services.consts.actions import (
    ACTION_COMPLETED_STATUS,
    ACTION_FAILED_STATUSES,
    ACTION_ITEM_PATH,
)
from redis_enterprise_services.dtos.cluster.cluster_answer import ClusterAction
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterCall
from redis_enterprise_services.exceptions.cluster import ClusterActionFailedError, ClusterActionTimeoutError

logger: logging.Logger = logging.getLogger(name=__name__)

CLUSTER_ACTION: TypeAdapter[ClusterAction] = TypeAdapter(type=ClusterAction)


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

    def read(self) -> ClusterAction:
        body: JsonValue = self._connection.send(
            call=ClusterCall(method=HTTPMethod.GET, path=ACTION_ITEM_PATH.format(uid=self._action_uid))
        ).body
        return parse_cluster_body(
            body=body, adapter=CLUSTER_ACTION, message_prefix=f"{self.subject} answered without"
        )

    def status_of(self, *, answer: ClusterAction) -> str:
        return answer.status

    def failure_error(self, *, status: str, last_read: ClusterAction) -> ClusterActionFailedError:
        logger.warning(msg=f"the body of failed {self.subject}: {last_read}")
        return ClusterActionFailedError(message=f"{self.subject} ended as {status}")

    def timeout_error(self) -> ClusterActionTimeoutError:
        return ClusterActionTimeoutError(message=f"{self.subject} did not complete in {self.wait.timeout}")
