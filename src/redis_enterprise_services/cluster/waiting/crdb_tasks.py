import logging
from collections.abc import Callable
from uuid import NAMESPACE_URL, uuid5

from pydantic import JsonValue

from redis_enterprise_services.cluster.bodies import required_string_field
from redis_enterprise_services.cluster.cluster_connections import ClusterConnections
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.rejection_kind import (
    is_definite_refusal,
    is_not_found,
    is_safe_to_read_again,
)
from redis_enterprise_services.cluster.waiting.status_polling import StatusPolling
from redis_enterprise_services.cluster.waiting.watched_crdb_task import WatchedCrdbTask, read_crdb_task
from redis_enterprise_services.config.redis_api.redis_api_settings import CrdbTaskSettings
from redis_enterprise_services.consts.cluster_api import STATUS_FIELD
from redis_enterprise_services.consts.crdbs import (
    CRDB_TASK_COMPLETED_STATUS,
    CRDB_TASK_FAILED_STATUSES,
    EXISTING_CRDB_TASK_ERROR_CODE,
    UNDO_TASK_ID_NAMESPACE,
)
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError, with_cluster_url
from redis_enterprise_services.exceptions.cluster import (
    ClusterRejectedRequestError,
    CrdbTaskFailedError,
    CrdbTaskReadRefusedError,
    CrdbTaskUnansweredError,
)

logger: logging.Logger = logging.getLogger(name=__name__)


class CrdbTasks:
    def __init__(
        self, *, status_polling: StatusPolling, settings: CrdbTaskSettings, connections: ClusterConnections
    ) -> None:
        self._status_polling: StatusPolling = status_polling
        self._settings: CrdbTaskSettings = settings
        self._connections: ClusterConnections = connections

    def wait_until_finished(self, *, cluster: ClusterAddress, task_id: str) -> JsonValue:
        watched: WatchedCrdbTask = WatchedCrdbTask(
            connection=self._connections.open(address=cluster), task_id=task_id, wait=self._settings.wait
        )
        try:
            return self._status_polling.wait_for(watched=watched)
        except RedisEnterpriseServicesError as error:
            with_cluster_url(error=error, cluster_url=cluster.api_url)
            if not is_definite_refusal(error=error):
                raise
            raise CrdbTaskReadRefusedError(
                message=f"CRDB task {task_id} could not be read, so its outcome is unknown: {error.message}",
                cluster=error.cluster,
            ) from error

    def wait_after_send(self, *, cluster: ClusterAddress, task_id: str) -> JsonValue:
        try:
            return self.wait_until_finished(cluster=cluster, task_id=task_id)
        except RedisEnterpriseServicesError as error:
            if not is_safe_to_read_again(error=error):
                raise
            raise CrdbTaskUnansweredError(
                message=f"CRDB task {task_id} was sent but no read of it succeeded in its whole wait, so its "
                f"outcome is unknown: {error.message}",
                cluster=error.cluster,
            ) from error

    def read_task(self, *, cluster: ClusterAddress, task_id: str) -> JsonValue:
        return read_crdb_task(connection=self._connections.open(address=cluster), task_id=task_id)

    def send_or_join(self, *, send: Callable[[], None], task_id: str) -> None:
        try:
            send()
        except ClusterRejectedRequestError as error:
            if error.cluster_error_code != EXISTING_CRDB_TASK_ERROR_CODE:
                raise
            logger.info(msg=f"CRDB task {task_id} already reached the cluster, waiting for it")

    def task_or_none(self, *, cluster: ClusterAddress, task_id: str) -> JsonValue | None:
        try:
            return self.read_task(cluster=cluster, task_id=task_id)
        except ClusterRejectedRequestError as error:
            if not is_not_found(error=error):
                raise
            logger.info(msg=f"CRDB task {task_id} is unknown to the cluster")
            return None

    def finished_task(self, *, cluster: ClusterAddress, task: JsonValue, task_id: str) -> JsonValue:
        if is_finished(task=task):
            return task
        if is_running(task=task):
            logger.info(msg=f"CRDB task {task_id} is still {status_of(task=task)}, waiting for it")
        return self.wait_until_finished(cluster=cluster, task_id=task_id)

    def settle(self, *, cluster: ClusterAddress, task_id: str) -> None:
        task: JsonValue | None = self.task_or_none(cluster=cluster, task_id=task_id)
        if task is None or not is_running(task=task):
            return
        logger.info(msg=f"waiting for CRDB task {task_id} to end before deciding")
        try:
            self.wait_until_finished(cluster=cluster, task_id=task_id)
        except CrdbTaskFailedError:
            logger.info(msg=f"CRDB task {task_id} ended without applying its change")


def status_of(*, task: JsonValue) -> str:
    return required_string_field(
        body=task, name=STATUS_FIELD, missing_message=f"a CRDB task answered without {STATUS_FIELD}"
    )


def is_finished(*, task: JsonValue) -> bool:
    return status_of(task=task) == CRDB_TASK_COMPLETED_STATUS


def is_running(*, task: JsonValue) -> bool:
    return not is_finished(task=task) and status_of(task=task) not in CRDB_TASK_FAILED_STATUSES


def undo_task_id(*, task_id: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"{UNDO_TASK_ID_NAMESPACE}/{task_id}"))
