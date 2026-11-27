import logging
from collections.abc import Callable
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, uuid5

from pydantic import JsonValue

from redis_enterprise_services.cluster.bodies import (
    STATUS_FIELD,
    list_field,
    required_string_field,
    string_field,
)
from redis_enterprise_services.cluster.edge_cluster_api_caller import EdgeClusterApiCaller
from redis_enterprise_services.cluster.models import ClusterTarget
from redis_enterprise_services.cluster.rejection_kind import is_not_found
from redis_enterprise_services.cluster.waiting.status_polling import StatusPolling
from redis_enterprise_services.config.redis_api_settings import CrdbTaskSettings
from redis_enterprise_services.enums.cluster import HttpMethod
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError, with_cluster_url
from redis_enterprise_services.exceptions.cluster import (
    ClusterRejectedRequestError,
    CrdbTaskFailedError,
    CrdbTaskTimeoutError,
)

logger: logging.Logger = logging.getLogger(name=__name__)

CRDB_TASK_PATH: str = "/v1/crdb_tasks/{uid}"
CRDB_TASK_FINISHED: str = "finished"
CRDB_TASK_FAILED_STATUSES: frozenset[str] = frozenset({"failed", "canceled"})
CRDB_TASK_ERRORS_FIELD: str = "errors"
CRDB_TASK_ERROR_CLUSTER_FIELD: str = "cluster_name"
CRDB_TASK_ERROR_CODE_FIELD: str = "error_code"
EXISTING_TASK_ERROR_CODE: str = "job_exists"
UNDO_TASK_ID_NAMESPACE: str = "redis-enterprise-services/crdb-undo-task"


class CrdbTasks:
    def __init__(
        self,
        *,
        cluster_api_caller: EdgeClusterApiCaller,
        status_polling: StatusPolling,
        settings: CrdbTaskSettings,
    ) -> None:
        self._cluster_api_caller: EdgeClusterApiCaller = cluster_api_caller
        self._status_polling: StatusPolling = status_polling
        self._settings: CrdbTaskSettings = settings

    def wait_until_finished(self, *, target: ClusterTarget, task_id: str) -> JsonValue:
        try:
            return self._status_polling.wait_for(
                read=lambda: self.read_task(target=target, task_id=task_id),
                fields_of=lambda task_body: task_body,
                done_status=CRDB_TASK_FINISHED,
                failed_statuses=CRDB_TASK_FAILED_STATUSES,
                failed=lambda status, task_body: task_failed(
                    target=target, task_id=task_id, status=status, task_body=task_body
                ),
                timed_out=lambda: CrdbTaskTimeoutError(
                    message=f"CRDB task {task_id} did not finish in {self._settings.wait.timeout} "
                    "and may still finish"
                ),
                subject=f"CRDB task {task_id}",
                wait=self._settings.wait,
            )
        except RedisEnterpriseServicesError as error:
            with_cluster_url(error=error, cluster_url=target.api_url)
            raise

    def read_task(self, *, target: ClusterTarget, task_id: str) -> JsonValue:
        return self._cluster_api_caller.send(
            target=target, method=HttpMethod.GET, path=CRDB_TASK_PATH.format(uid=task_id)
        ).body

    def send_or_join(self, *, send: Callable[[], None], task_id: str) -> None:
        try:
            send()
        except ClusterRejectedRequestError as error:
            if error.cluster_error_code != EXISTING_TASK_ERROR_CODE:
                raise
            logger.info(msg=f"CRDB task {task_id} already reached the cluster, waiting for it")

    def task_or_none(self, *, target: ClusterTarget, task_id: str) -> JsonValue | None:
        try:
            return self.read_task(target=target, task_id=task_id)
        except ClusterRejectedRequestError as error:
            if not is_not_found(error=error):
                raise
            logger.info(msg=f"CRDB task {task_id} is unknown to the cluster")
            return None

    def finished_task(self, *, target: ClusterTarget, task: JsonValue, task_id: str) -> JsonValue:
        if is_finished(task=task):
            return task
        if is_running(task=task):
            logger.info(msg=f"CRDB task {task_id} is still {status_of(task=task)}, waiting for it")
        return self.wait_until_finished(target=target, task_id=task_id)

    def settle(self, *, target: ClusterTarget, task_id: str) -> None:
        task: JsonValue | None = self.task_or_none(target=target, task_id=task_id)
        if task is None or not is_running(task=task):
            return
        logger.info(msg=f"waiting for CRDB task {task_id} to end before deciding")
        try:
            self.wait_until_finished(target=target, task_id=task_id)
        except CrdbTaskFailedError:
            logger.info(msg=f"CRDB task {task_id} ended without applying its change")


def undo_task_id(*, task_id: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"{UNDO_TASK_ID_NAMESPACE}/{task_id}"))


def status_of(*, task: JsonValue) -> str:
    return required_string_field(
        body=task, name=STATUS_FIELD, missing_message=f"a CRDB task answered without {STATUS_FIELD}"
    )


def is_finished(*, task: JsonValue) -> bool:
    return status_of(task=task) == CRDB_TASK_FINISHED


def has_failed(*, task: JsonValue) -> bool:
    return status_of(task=task) in CRDB_TASK_FAILED_STATUSES


def is_running(*, task: JsonValue) -> bool:
    return not is_finished(task=task) and not has_failed(task=task)


def task_failed(
    *, target: ClusterTarget, task_id: str, status: str, task_body: JsonValue
) -> CrdbTaskFailedError:
    logger.warning(msg=f"the body of {status} CRDB task {task_id}: {task_body}")
    errors: list[JsonValue] = list_field(body=task_body, name=CRDB_TASK_ERRORS_FIELD)
    failing_sites: list[str] = list(dict.fromkeys(failing_site(error=error) for error in errors))
    return CrdbTaskFailedError(
        message=f"CRDB task {task_id} ended as {status}"
        + (f" on {', '.join(failing_sites)}" if failing_sites else ""),
        cluster_error_code=error_code_of_the_polled_cluster(target=target, errors=errors),
    )


def error_code_of_the_polled_cluster(*, target: ClusterTarget, errors: list[JsonValue]) -> str | None:
    polled_host: str | None = urlsplit(target.api_url).hostname
    codes: set[str | None] = {
        string_field(body=error, name=CRDB_TASK_ERROR_CODE_FIELD)
        for error in errors
        if (string_field(body=error, name=CRDB_TASK_ERROR_CLUSTER_FIELD) or "").lower() == polled_host
    }
    return codes.pop() if len(codes) == 1 else None


def failing_site(*, error: JsonValue) -> str:
    cluster_name: str | None = string_field(body=error, name=CRDB_TASK_ERROR_CLUSTER_FIELD)
    error_code: str | None = string_field(body=error, name=CRDB_TASK_ERROR_CODE_FIELD)
    return f"{cluster_name or 'an unnamed cluster'}" + ("" if error_code is None else f" ({error_code})")
