import logging
from http import HTTPMethod

from pydantic import JsonValue

from redis_enterprise_services.cluster.edge_cluster_api_caller import EdgeClusterApiCaller
from redis_enterprise_services.cluster.models import ClusterTarget
from redis_enterprise_services.cluster.waiting.status_polling import StatusPolling
from redis_enterprise_services.config.redis_api.redis_api_settings import ActionSettings, WaitSettings
from redis_enterprise_services.consts.actions import (
    ACTION_COMPLETED_STATUS,
    ACTION_FAILED_STATUSES,
    ACTION_ITEM_PATH,
)
from redis_enterprise_services.exceptions.cluster import ClusterActionFailedError, ClusterActionTimeoutError

logger: logging.Logger = logging.getLogger(name=__name__)


class WatchedAction:
    def __init__(
        self,
        *,
        cluster_api_caller: EdgeClusterApiCaller,
        target: ClusterTarget,
        action_uid: str,
        wait: WaitSettings,
    ) -> None:
        self._cluster_api_caller: EdgeClusterApiCaller = cluster_api_caller
        self._target: ClusterTarget = target
        self._action_uid: str = action_uid
        self.wait: WaitSettings = wait
        self.subject: str = f"action {action_uid}"
        self.done_status: str = ACTION_COMPLETED_STATUS
        self.failed_statuses: frozenset[str] = ACTION_FAILED_STATUSES

    def read(self) -> JsonValue:
        return self._cluster_api_caller.send(
            target=self._target, method=HTTPMethod.GET, path=ACTION_ITEM_PATH.format(uid=self._action_uid)
        ).body

    def fields_of(self, read: JsonValue) -> JsonValue:
        return read

    def failure(self, *, status: str, last_read: JsonValue) -> ClusterActionFailedError:
        logger.warning(msg=f"the body of failed {self.subject}: {last_read}")
        return ClusterActionFailedError(message=f"{self.subject} ended as {status}")

    def timeout(self) -> ClusterActionTimeoutError:
        return ClusterActionTimeoutError(message=f"{self.subject} did not complete in {self.wait.timeout}")


class PollingActionWaiter:
    def __init__(
        self,
        *,
        cluster_api_caller: EdgeClusterApiCaller,
        status_polling: StatusPolling,
        settings: ActionSettings,
    ) -> None:
        self._cluster_api_caller: EdgeClusterApiCaller = cluster_api_caller
        self._status_polling: StatusPolling = status_polling
        self._settings: ActionSettings = settings

    def wait_until_completed(self, *, target: ClusterTarget, action_uid: str | None) -> None:
        if action_uid is None:
            return
        self._status_polling.wait_for(
            watched=WatchedAction(
                cluster_api_caller=self._cluster_api_caller,
                target=target,
                action_uid=action_uid,
                wait=self._settings.wait,
            )
        )
