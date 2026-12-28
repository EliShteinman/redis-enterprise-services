import logging
from http import HTTPMethod
from urllib.parse import urlsplit

from pydantic import JsonValue, TypeAdapter

from redis_enterprise_services.cluster.bodies import parse_cluster_body
from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.config.redis_api.redis_api_settings import WaitSettings
from redis_enterprise_services.consts.crdbs import (
    CRDB_TASK_COMPLETED_STATUS,
    CRDB_TASK_FAILED_STATUSES,
    CRDB_TASK_ITEM_PATH,
)
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterCall
from redis_enterprise_services.dtos.cluster.crdb_task import CrdbTask, CrdbTaskError
from redis_enterprise_services.exceptions.cluster import CrdbTaskFailedError, CrdbTaskTimeoutError

logger: logging.Logger = logging.getLogger(name=__name__)

CRDB_TASK: TypeAdapter[CrdbTask] = TypeAdapter(type=CrdbTask)


class WatchedCrdbTask:
    def __init__(self, *, connection: ClusterConnection, task_id: str, wait: WaitSettings) -> None:
        self._connection: ClusterConnection = connection
        self._task_id: str = task_id
        self.wait: WaitSettings = wait
        self.subject: str = f"CRDB task {task_id}"
        self.done_status: str = CRDB_TASK_COMPLETED_STATUS
        self.failed_statuses: frozenset[str] = CRDB_TASK_FAILED_STATUSES

    def read(self) -> CrdbTask:
        return read_crdb_task(connection=self._connection, task_id=self._task_id)

    def fields_of(self, answer: CrdbTask) -> JsonValue:
        return answer.model_dump(mode="json")

    def failure_error(self, *, status: str, last_read: CrdbTask) -> CrdbTaskFailedError:
        return crdb_task_failed_error(
            polled_api_url=self._connection.api_url, task_id=self._task_id, task=last_read
        )

    def timeout_error(self) -> CrdbTaskTimeoutError:
        return CrdbTaskTimeoutError(
            message=f"{self.subject} did not finish in {self.wait.timeout} and may still finish"
        )


def read_crdb_task(*, connection: ClusterConnection, task_id: str) -> CrdbTask:
    body: JsonValue = connection.send(
        call=ClusterCall(method=HTTPMethod.GET, path=CRDB_TASK_ITEM_PATH.format(uid=task_id))
    ).body
    return crdb_task_of(body=body, subject=f"CRDB task {task_id}")


def crdb_task_of(*, body: JsonValue, subject: str) -> CrdbTask:
    return parse_cluster_body(body=body, adapter=CRDB_TASK, message_prefix=f"{subject} answered without")


def crdb_task_failed_error(*, polled_api_url: str, task_id: str, task: CrdbTask) -> CrdbTaskFailedError:
    logger.warning(msg=f"the body of {task.status} CRDB task {task_id}: {task}")
    return CrdbTaskFailedError(
        message=crdb_task_failure_message(task_id=task_id, task=task),
        cluster_error_code=error_code_of_the_polled_cluster(
            polled_api_url=polled_api_url, errors=task.errors
        ),
    )


def crdb_task_failure_message(*, task_id: str, task: CrdbTask) -> str:
    ended: str = f"CRDB task {task_id} ended as {task.status}"
    distinct_failing_sites: list[str] = list(dict.fromkeys(error.failing_site for error in task.errors))
    return f"{ended} on {', '.join(distinct_failing_sites)}" if distinct_failing_sites else ended


def error_code_of_the_polled_cluster(*, polled_api_url: str, errors: list[CrdbTaskError]) -> str | None:
    polled_cluster: str | None = urlsplit(polled_api_url).hostname
    codes_on_polled_cluster: set[str | None] = {
        error.error_code for error in errors if error.happened_on(cluster=polled_cluster)
    }
    match list(codes_on_polled_cluster):
        case [only_code]:
            return only_code
        case _:
            return None
