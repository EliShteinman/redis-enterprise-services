from datetime import timedelta
from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import JsonValue

from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.cluster_connections import ClusterConnections
from redis_enterprise_services.cluster.models import ClusterAddress, SuccessfulClusterResponse
from redis_enterprise_services.cluster.waiting.read_again_polling import ReadAgainPolling
from redis_enterprise_services.cluster.waiting.status_polling import StatusPolling
from redis_enterprise_services.config.redis_api.redis_api_settings import (
    CrdbTaskSettings,
    CrdbTaskWaitSettings,
)
from redis_enterprise_services.crdbs.crdb_tasks import CrdbTasks
from redis_enterprise_services.dtos.cluster.crdb_task import CrdbTask
from redis_enterprise_services.exceptions.base import ClusterErrorDetails, RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import (
    ClusterRejectedRequestError,
    CrdbTaskFailedError,
    CrdbTaskReadRefusedError,
    CrdbTaskTimeoutError,
    CrdbTaskUnansweredError,
)
from redis_enterprise_services.exceptions.cluster_client import (
    ClusterClientRejectedRequestError,
    ClusterClientUnreachableError,
)
from redis_enterprise_services.timing.deadline_polling import DeadlinePolling

API_URL: str = "https://cluster.local:9443"
CLUSTER: ClusterAddress = ClusterAddress(network="local", api_url=API_URL)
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


def connection_failing_with(*, error: RedisEnterpriseServicesError) -> MagicMock:
    connection: MagicMock = create_autospec(spec=ClusterConnection, instance=True)
    connection.api_url = API_URL
    connection.send.side_effect = error
    return connection


def tasks(*, connection: MagicMock) -> CrdbTasks:
    simulated_time: SimulatedTime = SimulatedTime()
    connections: MagicMock = create_autospec(spec=ClusterConnections, instance=True)
    connections.open.return_value = connection
    return CrdbTasks(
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
        connections=connections,
    )


def test_a_finished_task_is_returned() -> None:
    finished: JsonValue = {"status": "finished", "crdb_guid": "d71cefce-4e31-41fd-b654-37cbb2f39a01"}

    assert tasks(connection=connection_answering(task_body=finished)).wait_until_finished(
        cluster=CLUSTER, task_id=TASK_ID
    ) == CrdbTask(status="finished", errors=[], crdb_guid="d71cefce-4e31-41fd-b654-37cbb2f39a01")


def test_a_task_failed_on_the_polled_cluster_keeps_its_error_code() -> None:
    failed_here: JsonValue = {
        "status": "failed",
        "errors": [{"cluster_name": "Cluster.local", "error_code": "db_create_failed"}],
    }

    with pytest.raises(expected_exception=CrdbTaskFailedError) as failure:
        tasks(connection=connection_answering(task_body=failed_here)).wait_until_finished(
            cluster=CLUSTER, task_id=TASK_ID
        )

    assert failure.value.cluster == ClusterErrorDetails(url=API_URL, error_code="db_create_failed")


def test_a_task_failed_on_another_site_gives_no_error_code_for_the_polled_cluster() -> None:
    with pytest.raises(expected_exception=CrdbTaskFailedError) as failure:
        tasks(connection=connection_answering(task_body=FAILED_TASK)).wait_until_finished(
            cluster=CLUSTER, task_id=TASK_ID
        )

    assert failure.value.cluster == ClusterErrorDetails(url=API_URL, error_code=None)


def test_a_failed_task_names_the_site_and_not_the_description() -> None:
    with pytest.raises(expected_exception=CrdbTaskFailedError) as failure:
        tasks(connection=connection_answering(task_body=FAILED_TASK)).wait_until_finished(
            cluster=CLUSTER, task_id=TASK_ID
        )

    assert (
        failure.value.message == f"CRDB task {TASK_ID} ended as failed on cluster2.local (db_create_failed)"
    )


def test_a_task_that_never_finishes_times_out() -> None:
    with pytest.raises(expected_exception=CrdbTaskTimeoutError):
        tasks(connection=connection_answering(task_body={"status": "started"})).wait_until_finished(
            cluster=CLUSTER, task_id=TASK_ID
        )


def test_a_task_canceled_without_errors_still_fails_with_its_status() -> None:
    with pytest.raises(expected_exception=CrdbTaskFailedError) as failure:
        tasks(connection=connection_answering(task_body={"status": "canceled"})).wait_until_finished(
            cluster=CLUSTER, task_id=TASK_ID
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
        tasks(connection=connection_answering(task_body=failed_on_two)).wait_until_finished(
            cluster=CLUSTER, task_id=TASK_ID
        )

    assert "cluster1.local (db_create_failed), cluster2.local (busy)" in failure.value.message


@pytest.mark.parametrize(
    argnames="task_body", argvalues=[FAILED_TASK, {"status": "started"}, {"crdb_guid": "g"}]
)
def test_a_task_that_ends_badly_names_the_cluster_it_was_read_from(task_body: JsonValue) -> None:
    with pytest.raises(expected_exception=RedisEnterpriseServicesError) as failure:
        tasks(connection=connection_answering(task_body=task_body)).wait_until_finished(
            cluster=CLUSTER, task_id=TASK_ID
        )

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
        tasks(connection=connection_answering(task_body=failed_on_two)).wait_until_finished(
            cluster=CLUSTER, task_id=TASK_ID
        )

    assert failure.value.cluster == ClusterErrorDetails(url=API_URL, error_code="db_create_failed")


REFUSALS: list[RedisEnterpriseServicesError] = [
    ClusterRejectedRequestError(message="m", cluster_status_code=401, cluster_error_code=None),
    ClusterRejectedRequestError(message="m", cluster_status_code=403, cluster_error_code="forbidden"),
    ClusterRejectedRequestError(message="m", cluster_status_code=404, cluster_error_code="not_found"),
    ClusterClientRejectedRequestError(message="m"),
]
TEMPORARY_ERRORS: list[RedisEnterpriseServicesError] = [
    ClusterRejectedRequestError(message="m", cluster_status_code=503, cluster_error_code=None),
    ClusterRejectedRequestError(message="m", cluster_status_code=409, cluster_error_code="busy"),
    ClusterClientUnreachableError(message="m"),
]


@pytest.mark.parametrize(argnames="refusal", argvalues=REFUSALS)
def test_a_refused_task_read_leaves_the_outcome_unknown(refusal: RedisEnterpriseServicesError) -> None:
    with pytest.raises(CrdbTaskReadRefusedError):
        tasks(connection=connection_failing_with(error=refusal)).wait_until_finished(
            cluster=CLUSTER, task_id=TASK_ID
        )


def test_a_refused_task_read_keeps_the_cluster_error_code_and_url() -> None:
    refusal: ClusterRejectedRequestError = ClusterRejectedRequestError(
        message="m", cluster_status_code=403, cluster_error_code="forbidden"
    )

    with pytest.raises(CrdbTaskReadRefusedError) as raised:
        tasks(connection=connection_failing_with(error=refusal)).wait_until_finished(
            cluster=CLUSTER, task_id=TASK_ID
        )

    assert raised.value.cluster == ClusterErrorDetails(url=API_URL, error_code="forbidden")


@pytest.mark.parametrize(argnames="temporary", argvalues=TEMPORARY_ERRORS)
def test_a_temporary_error_for_the_whole_wait_leaves_the_wait_as_it_is(
    temporary: RedisEnterpriseServicesError,
) -> None:
    with pytest.raises(type(temporary)):
        tasks(connection=connection_failing_with(error=temporary)).wait_until_finished(
            cluster=CLUSTER, task_id=TASK_ID
        )


@pytest.mark.parametrize(argnames="temporary", argvalues=TEMPORARY_ERRORS)
def test_a_temporary_error_for_the_whole_wait_after_a_send_leaves_the_outcome_unknown(
    temporary: RedisEnterpriseServicesError,
) -> None:
    with pytest.raises(CrdbTaskUnansweredError):
        tasks(connection=connection_failing_with(error=temporary)).wait_after_send(
            cluster=CLUSTER, task_id=TASK_ID
        )


def test_a_sent_task_that_already_failed_is_not_read_again() -> None:
    connection: MagicMock = connection_answering(task_body=FAILED_TASK)

    with pytest.raises(CrdbTaskFailedError):
        tasks(connection=connection).finish_if_sent(cluster=CLUSTER, task_id=TASK_ID)

    connection.send.assert_called_once()


def test_a_sent_task_that_already_failed_names_the_cluster_it_was_read_from() -> None:
    with pytest.raises(CrdbTaskFailedError) as failure:
        tasks(connection=connection_answering(task_body=FAILED_TASK)).finish_if_sent(
            cluster=CLUSTER, task_id=TASK_ID
        )

    assert failure.value.cluster == ClusterErrorDetails(url=API_URL, error_code=None)
