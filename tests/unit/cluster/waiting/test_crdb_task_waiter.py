from datetime import timedelta
from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import JsonValue

from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.models import SuccessfulClusterResponse
from redis_enterprise_services.cluster.waiting.crdb_task_waiter import CrdbTaskWaiter
from redis_enterprise_services.cluster.waiting.read_again_polling import ReadAgainPolling
from redis_enterprise_services.cluster.waiting.status_polling import StatusPolling
from redis_enterprise_services.config.redis_api.redis_api_settings import (
    CrdbTaskSettings,
    CrdbTaskWaitSettings,
)
from redis_enterprise_services.dtos.cluster.crdb_task import CrdbTask
from redis_enterprise_services.exceptions.base import ClusterErrorDetails, RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import CrdbTaskFailedError, CrdbTaskTimeoutError
from redis_enterprise_services.timing.deadline_polling import DeadlinePolling

API_URL: str = "https://cluster.local:9443"
TASK_ID: str = "16a0c036-6d3a-4ad0-9352-a56108ea8138"
FAILED_TASK: JsonValue = {
    "status": "failed",
    "errors": [
        {
            "cluster_name": "cluster2.local",
            "description": "Unavailable or invalid port (status code 406)",
            "error_code": "db_create_failed",
        }
    ],
}


class SimulatedTime:
    def __init__(self) -> None:
        self._now: float = 0.0

    def monotonic(self) -> float:
        return self._now

    def sleep(self, duration: timedelta) -> None:
        self._now += duration.total_seconds()


def connection_answering(*, task_body: JsonValue) -> MagicMock:
    connection: MagicMock = create_autospec(spec=ClusterConnection, instance=True)
    connection.api_url = API_URL
    connection.send.return_value = SuccessfulClusterResponse(body=task_body, cluster_state_id=None)
    return connection


def waiter() -> CrdbTaskWaiter:
    simulated_time: SimulatedTime = SimulatedTime()
    return CrdbTaskWaiter(
        status_polling=StatusPolling(
            read_again_polling=ReadAgainPolling(
                deadline_polling=DeadlinePolling(
                    monotonic=simulated_time.monotonic, sleep=simulated_time.sleep
                )
            )
        ),
        settings=CrdbTaskSettings(
            wait=CrdbTaskWaitSettings(poll_interval=timedelta(seconds=1), timeout=timedelta(seconds=10))
        ),
    )


def test_a_finished_task_is_returned() -> None:
    finished: JsonValue = {"status": "finished", "crdb_guid": "d71cefce-4e31-41fd-b654-37cbb2f39a01"}

    assert waiter().wait_until_finished(
        connection=connection_answering(task_body=finished), task_id=TASK_ID
    ) == CrdbTask(status="finished", errors=[])


def test_a_task_failed_on_the_polled_cluster_keeps_its_error_code() -> None:
    failed_here: JsonValue = {
        "status": "failed",
        "errors": [{"cluster_name": "Cluster.local", "error_code": "db_create_failed"}],
    }

    with pytest.raises(expected_exception=CrdbTaskFailedError) as failure:
        waiter().wait_until_finished(connection=connection_answering(task_body=failed_here), task_id=TASK_ID)

    assert failure.value.cluster == ClusterErrorDetails(url=API_URL, error_code="db_create_failed")


def test_a_task_failed_on_another_site_gives_no_error_code_for_the_polled_cluster() -> None:
    with pytest.raises(expected_exception=CrdbTaskFailedError) as failure:
        waiter().wait_until_finished(connection=connection_answering(task_body=FAILED_TASK), task_id=TASK_ID)

    assert failure.value.cluster == ClusterErrorDetails(url=API_URL, error_code=None)


def test_a_failed_task_names_the_site_and_not_the_description() -> None:
    with pytest.raises(expected_exception=CrdbTaskFailedError) as failure:
        waiter().wait_until_finished(connection=connection_answering(task_body=FAILED_TASK), task_id=TASK_ID)

    assert (
        failure.value.message == f"CRDB task {TASK_ID} ended as failed on cluster2.local (db_create_failed)"
    )


def test_a_task_that_never_finishes_times_out() -> None:
    with pytest.raises(expected_exception=CrdbTaskTimeoutError):
        waiter().wait_until_finished(
            connection=connection_answering(task_body={"status": "started"}), task_id=TASK_ID
        )


def test_a_task_canceled_without_errors_still_fails_with_its_status() -> None:
    with pytest.raises(expected_exception=CrdbTaskFailedError) as failure:
        waiter().wait_until_finished(
            connection=connection_answering(task_body={"status": "canceled"}), task_id=TASK_ID
        )

    assert failure.value.message == f"CRDB task {TASK_ID} ended as canceled"


def test_every_failing_site_is_named() -> None:
    failed_on_two: JsonValue = {
        "status": "failed",
        "errors": [
            {"cluster_name": "cluster1.local", "error_code": "db_create_failed"},
            {"cluster_name": "cluster2.local", "error_code": "busy"},
        ],
    }

    with pytest.raises(expected_exception=CrdbTaskFailedError) as failure:
        waiter().wait_until_finished(
            connection=connection_answering(task_body=failed_on_two), task_id=TASK_ID
        )

    assert "cluster1.local (db_create_failed), cluster2.local (busy)" in failure.value.message


@pytest.mark.parametrize(
    argnames="task_body", argvalues=[FAILED_TASK, {"status": "started"}, {"crdb_guid": "g"}]
)
def test_a_task_that_ends_badly_names_the_cluster_it_was_read_from(task_body: JsonValue) -> None:
    with pytest.raises(expected_exception=RedisEnterpriseServicesError) as failure:
        waiter().wait_until_finished(connection=connection_answering(task_body=task_body), task_id=TASK_ID)

    assert (failure.value.cluster or ClusterErrorDetails()).url == API_URL


def test_the_polled_cluster_keeps_its_error_code_when_another_site_failed_too() -> None:
    failed_on_two: JsonValue = {
        "status": "failed",
        "errors": [
            {"cluster_name": "cluster.local", "error_code": "db_create_failed"},
            {"cluster_name": "cluster2.local", "error_code": "busy"},
        ],
    }

    with pytest.raises(expected_exception=CrdbTaskFailedError) as failure:
        waiter().wait_until_finished(
            connection=connection_answering(task_body=failed_on_two), task_id=TASK_ID
        )

    assert failure.value.cluster == ClusterErrorDetails(url=API_URL, error_code="db_create_failed")
