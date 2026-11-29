import logging
from collections.abc import Callable
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, uuid5

from pydantic import JsonValue

from redis_enterprise_services.cluster.bodies import list_field, required_string_field, string_field
from redis_enterprise_services.cluster.edge_cluster_api_caller import EdgeClusterApiCaller
from redis_enterprise_services.cluster.models import ClusterTarget
from redis_enterprise_services.cluster.rejection_kind import (
    is_definite_refusal,
    is_not_found,
    is_safe_to_read_again,
)
from redis_enterprise_services.cluster.waiting.status_polling import StatusPolling
from redis_enterprise_services.config.redis_api.redis_api_settings import ClusterApiSettings, CrdbTaskSettings
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.enums.cluster import HttpMethod
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError, with_cluster_url
from redis_enterprise_services.exceptions.cluster import (
    ClusterRejectedRequestError,
    CrdbTaskFailedError,
    CrdbTaskReadRefusedError,
    CrdbTaskTimeoutError,
    CrdbTaskUnansweredError,
)

logger: logging.Logger = logging.getLogger(name=__name__)

UNDO_TASK_ID_NAMESPACE: str = "redis-enterprise-services/crdb-undo-task"


class CrdbTasks:
    def __init__(
        self,
        *,
        cluster_api_caller: EdgeClusterApiCaller,
        status_polling: StatusPolling,
        settings: CrdbTaskSettings,
        cluster_api: ClusterApiSettings,
        errors: ErrorSettings,
    ) -> None:
        self._cluster_api_caller: EdgeClusterApiCaller = cluster_api_caller
        self._status_polling: StatusPolling = status_polling
        self._settings: CrdbTaskSettings = settings
        self._status_field: str = cluster_api.fields.status
        self._transient_codes: frozenset[str] = cluster_api.transient_error_codes
        self._unnamed_cluster: str = errors.messages.unnamed_cluster

    def wait_until_finished(self, *, target: ClusterTarget, task_id: str) -> JsonValue:
        try:
            return self._status_polling.wait_for(
                read=lambda: self.read_task(target=target, task_id=task_id),
                fields_of=lambda task_body: task_body,
                done_status=self._settings.completed_status,
                failed_statuses=self._settings.failed_statuses,
                failed=lambda status, task_body: task_failed(
                    settings=self._settings,
                    unnamed_cluster=self._unnamed_cluster,
                    target=target,
                    task_id=task_id,
                    status=status,
                    task_body=task_body,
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
            if not is_definite_refusal(error=error, transient_codes=self._transient_codes):
                raise
            raise CrdbTaskReadRefusedError(
                message=f"CRDB task {task_id} could not be read, so its outcome is unknown: {error.message}",
                cluster=error.cluster,
            ) from error

    def wait_after_send(self, *, target: ClusterTarget, task_id: str) -> JsonValue:
        try:
            return self.wait_until_finished(target=target, task_id=task_id)
        except RedisEnterpriseServicesError as error:
            if not is_safe_to_read_again(error=error, transient_codes=self._transient_codes):
                raise
            raise CrdbTaskUnansweredError(
                message=f"CRDB task {task_id} was sent but no read of it succeeded in its whole wait, so its "
                f"outcome is unknown: {error.message}",
                cluster=error.cluster,
            ) from error

    def read_task(self, *, target: ClusterTarget, task_id: str) -> JsonValue:
        return self._cluster_api_caller.send(
            target=target, method=HttpMethod.GET, path=self._settings.item_path.format(uid=task_id)
        ).body

    def send_or_join(self, *, send: Callable[[], None], task_id: str) -> None:
        try:
            send()
        except ClusterRejectedRequestError as error:
            if error.cluster_error_code != self._settings.existing_task_error_code:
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
        if self._is_finished(task=task):
            return task
        if self._is_running(task=task):
            logger.info(msg=f"CRDB task {task_id} is still {self._status_of(task=task)}, waiting for it")
        return self.wait_until_finished(target=target, task_id=task_id)

    def settle(self, *, target: ClusterTarget, task_id: str) -> None:
        task: JsonValue | None = self.task_or_none(target=target, task_id=task_id)
        if task is None or not self._is_running(task=task):
            return
        logger.info(msg=f"waiting for CRDB task {task_id} to end before deciding")
        try:
            self.wait_until_finished(target=target, task_id=task_id)
        except CrdbTaskFailedError:
            logger.info(msg=f"CRDB task {task_id} ended without applying its change")

    def _status_of(self, *, task: JsonValue) -> str:
        return required_string_field(
            body=task,
            name=self._status_field,
            missing_message=f"a CRDB task answered without {self._status_field}",
        )

    def _is_finished(self, *, task: JsonValue) -> bool:
        return self._status_of(task=task) == self._settings.completed_status

    def _is_running(self, *, task: JsonValue) -> bool:
        return (
            not self._is_finished(task=task)
            and self._status_of(task=task) not in self._settings.failed_statuses
        )


def undo_task_id(*, task_id: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"{UNDO_TASK_ID_NAMESPACE}/{task_id}"))


def task_failed(
    *,
    settings: CrdbTaskSettings,
    unnamed_cluster: str,
    target: ClusterTarget,
    task_id: str,
    status: str,
    task_body: JsonValue,
) -> CrdbTaskFailedError:
    logger.warning(msg=f"the body of {status} CRDB task {task_id}: {task_body}")
    errors: list[JsonValue] = list_field(body=task_body, name=settings.errors_field)
    failing_sites: list[str] = list(
        dict.fromkeys(
            failing_site(settings=settings, unnamed_cluster=unnamed_cluster, error=error) for error in errors
        )
    )
    return CrdbTaskFailedError(
        message=f"CRDB task {task_id} ended as {status}"
        + (f" on {', '.join(failing_sites)}" if failing_sites else ""),
        cluster_error_code=error_code_of_the_polled_cluster(settings=settings, target=target, errors=errors),
    )


def error_code_of_the_polled_cluster(
    *, settings: CrdbTaskSettings, target: ClusterTarget, errors: list[JsonValue]
) -> str | None:
    polled_host: str | None = urlsplit(target.api_url).hostname
    codes: set[str | None] = {
        string_field(body=error, name=settings.error_code_field)
        for error in errors
        if (string_field(body=error, name=settings.error_cluster_field) or "").lower() == polled_host
    }
    return codes.pop() if len(codes) == 1 else None


def failing_site(*, settings: CrdbTaskSettings, unnamed_cluster: str, error: JsonValue) -> str:
    cluster_name: str | None = string_field(body=error, name=settings.error_cluster_field)
    error_code: str | None = string_field(body=error, name=settings.error_code_field)
    return f"{cluster_name or unnamed_cluster}" + ("" if error_code is None else f" ({error_code})")
