import logging
from collections.abc import Callable
from uuid import NAMESPACE_URL, uuid5

from redis_enterprise_services.cluster.cluster_connections import ClusterConnections
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.rejection_kind import (
    is_definite_refusal,
    is_not_found,
    is_safe_to_read_again,
)
from redis_enterprise_services.cluster.waiting.status_polling import StatusPolling
from redis_enterprise_services.cluster.waiting.watched_crdb_task import (
    WatchedCrdbTask,
    crdb_task_failed_error,
    read_crdb_task,
)
from redis_enterprise_services.config.redis_api.redis_api_settings import CrdbTaskSettings
from redis_enterprise_services.consts.crdbs import EXISTING_CRDB_TASK_ERROR_CODE, UNDO_TASK_ID_NAMESPACE
from redis_enterprise_services.dtos.cluster.crdb_task import CrdbTask
from redis_enterprise_services.exceptions.base import (
    RedisEnterpriseServicesError,
    add_cluster_url_unless_known,
)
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

    def wait_until_finished(self, *, cluster: ClusterAddress, task_id: str) -> CrdbTask:
        watched: WatchedCrdbTask = WatchedCrdbTask(
            connection=self._connections.open(address=cluster), task_id=task_id, wait=self._settings.wait
        )
        try:
            return self._status_polling.wait_for(watched=watched)
        except RedisEnterpriseServicesError as error:
            add_cluster_url_unless_known(error=error, cluster_url=cluster.api_url)
            if not is_definite_refusal(error=error):
                raise
            raise read_refused_error(task_id=task_id, error=error) from error

    def wait_after_send(self, *, cluster: ClusterAddress, task_id: str) -> CrdbTask:
        try:
            return self.wait_until_finished(cluster=cluster, task_id=task_id)
        except RedisEnterpriseServicesError as error:
            if not is_safe_to_read_again(error=error):
                raise
            raise unanswered_error(task_id=task_id, error=error) from error

    def send_and_wait(self, *, send: Callable[[], None], cluster: ClusterAddress, task_id: str) -> CrdbTask:
        self.send_or_join(send=send, task_id=task_id)
        return self.wait_after_send(cluster=cluster, task_id=task_id)

    def send_or_join(self, *, send: Callable[[], None], task_id: str) -> None:
        try:
            send()
        except ClusterRejectedRequestError as error:
            if error.cluster_error_code != EXISTING_CRDB_TASK_ERROR_CODE:
                raise
            logger.info(msg=f"CRDB task {task_id} already reached the cluster, waiting for it")

    def finish_if_sent(self, *, cluster: ClusterAddress, task_id: str) -> CrdbTask | None:
        task: CrdbTask | None = self._read_task_unless_unknown(cluster=cluster, task_id=task_id)
        if not task:
            return None
        return self._finished_task(cluster=cluster, task=task, task_id=task_id)

    def wait_if_running(self, *, cluster: ClusterAddress, task_id: str) -> None:
        task: CrdbTask | None = self._read_task_unless_unknown(cluster=cluster, task_id=task_id)
        if not task or not task.is_running:
            return
        logger.info(msg=f"waiting for CRDB task {task_id} to end before deciding")
        self._wait_ignoring_failure(cluster=cluster, task_id=task_id)

    def wait_if_task_or_undo_is_running(self, *, cluster: ClusterAddress, task_id: str) -> None:
        for sent_task_id in (task_id, undo_task_id(task_id=task_id)):
            self.wait_if_running(cluster=cluster, task_id=sent_task_id)

    def _read_task(self, *, cluster: ClusterAddress, task_id: str) -> CrdbTask:
        return read_crdb_task(connection=self._connections.open(address=cluster), task_id=task_id)

    def _read_task_unless_unknown(self, *, cluster: ClusterAddress, task_id: str) -> CrdbTask | None:
        try:
            return self._read_task(cluster=cluster, task_id=task_id)
        except ClusterRejectedRequestError as error:
            if not is_not_found(error=error):
                raise
            logger.info(msg=f"CRDB task {task_id} is unknown to the cluster")
            return None

    def _finished_task(self, *, cluster: ClusterAddress, task: CrdbTask, task_id: str) -> CrdbTask:
        if task.is_completed:
            return task
        if task.is_failed:
            raise add_cluster_url_unless_known(
                error=crdb_task_failed_error(polled_api_url=cluster.api_url, task_id=task_id, task=task),
                cluster_url=cluster.api_url,
            )
        logger.info(msg=f"CRDB task {task_id} is still {task.status}, waiting for it")
        return self.wait_until_finished(cluster=cluster, task_id=task_id)

    def _wait_ignoring_failure(self, *, cluster: ClusterAddress, task_id: str) -> None:
        try:
            self.wait_until_finished(cluster=cluster, task_id=task_id)
        except CrdbTaskFailedError:
            logger.info(msg=f"CRDB task {task_id} ended without applying its change")


def read_refused_error(*, task_id: str, error: RedisEnterpriseServicesError) -> CrdbTaskReadRefusedError:
    return CrdbTaskReadRefusedError(
        message=f"CRDB task {task_id} could not be read, so its outcome is unknown: {error.message}",
        cluster=error.cluster,
    )


def unanswered_error(*, task_id: str, error: RedisEnterpriseServicesError) -> CrdbTaskUnansweredError:
    return CrdbTaskUnansweredError(
        message=f"CRDB task {task_id} was sent but no read of it succeeded in its whole wait, so its "
        f"outcome is unknown: {error.message}",
        cluster=error.cluster,
    )


def undo_task_id(*, task_id: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"{UNDO_TASK_ID_NAMESPACE}/{task_id}"))
