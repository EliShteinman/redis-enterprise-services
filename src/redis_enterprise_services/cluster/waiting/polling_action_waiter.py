import logging

from pydantic import JsonValue

from redis_enterprise_services.cluster.edge_cluster_api_caller import EdgeClusterApiCaller
from redis_enterprise_services.cluster.models import ClusterTarget
from redis_enterprise_services.cluster.waiting.status_polling import StatusPolling
from redis_enterprise_services.config.redis_api_settings import ActionSettings
from redis_enterprise_services.enums.cluster import HttpMethod
from redis_enterprise_services.exceptions.cluster import ClusterActionFailedError, ClusterActionTimeoutError

logger: logging.Logger = logging.getLogger(name=__name__)

ACTION_PATH: str = "/v1/actions/{uid}"
ACTION_COMPLETED: str = "completed"
ACTION_FAILED_STATUSES: frozenset[str] = frozenset({"failed", "cancelled", "aborted"})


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

    def wait_until_completed(self, *, target: ClusterTarget, action_uid: str | None) -> JsonValue:
        if action_uid is None:
            return None
        return self._status_polling.wait_for(
            read=lambda: self._read_action_body(target=target, action_uid=action_uid),
            fields_of=lambda action_body: action_body,
            done_status=ACTION_COMPLETED,
            failed_statuses=ACTION_FAILED_STATUSES,
            failed=lambda status, action_body: action_failed(
                action_uid=action_uid, status=status, action_body=action_body
            ),
            timed_out=lambda: ClusterActionTimeoutError(
                message=f"action {action_uid} did not complete in {self._settings.wait.timeout}"
            ),
            subject=f"action {action_uid}",
            wait=self._settings.wait,
        )

    def _read_action_body(self, *, target: ClusterTarget, action_uid: str) -> JsonValue:
        return self._cluster_api_caller.send(
            target=target, method=HttpMethod.GET, path=ACTION_PATH.format(uid=action_uid)
        ).body


def action_failed(*, action_uid: str, status: str, action_body: JsonValue) -> ClusterActionFailedError:
    logger.warning(msg=f"the body of failed action {action_uid}: {action_body}")
    return ClusterActionFailedError(message=f"action {action_uid} ended as {status}")
