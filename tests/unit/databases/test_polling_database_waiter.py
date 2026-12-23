import time
from datetime import timedelta
from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import JsonValue

from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.models import ClusterAddress, SuccessfulClusterResponse
from redis_enterprise_services.cluster.waiting.read_again_polling import ReadAgainPolling
from redis_enterprise_services.cluster.waiting.status_polling import StatusPolling
from redis_enterprise_services.config.redis_api.redis_api_settings import DatabaseSettings, WaitSettings
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.databases.polling_database_waiter import PollingDatabaseWaiter
from redis_enterprise_services.databases.rest_database_fields_repository import RestDatabaseFieldsRepository
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.exceptions.cluster import (
    ClusterRejectedRequestError,
    DatabaseActivationTimeoutError,
    DatabaseCreationFailedError,
    UnreadableClusterResponseError,
)
from redis_enterprise_services.timing.deadline_polling import DeadlinePolling
from redis_enterprise_services.timing.sleep import sleep_for

ADDRESS: ClusterAddress = ClusterAddress(network="local", api_url="https://cluster.local:9443")


def answer(*, values: dict[str, JsonValue], cluster_state_id: int = 1) -> SuccessfulClusterResponse:
    return SuccessfulClusterResponse(body=values, cluster_state_id=cluster_state_id)


def fields_repositories_over(*, connection: MagicMock) -> MagicMock:
    fields_repositories: MagicMock = create_autospec(spec=DatabaseFieldsRepositoryOpener, instance=True)
    fields_repositories.open.return_value = RestDatabaseFieldsRepository(connection=connection)
    return fields_repositories


@pytest.fixture
def connection() -> MagicMock:
    return create_autospec(spec=ClusterConnection, instance=True)


@pytest.fixture
def waiter(connection: MagicMock) -> PollingDatabaseWaiter:
    short_wait: WaitSettings = WaitSettings(
        poll_interval=timedelta(milliseconds=1), timeout=timedelta(milliseconds=50)
    )
    database_settings: DatabaseSettings = DatabaseSettings.load().model_copy(update={"wait": short_wait})
    read_again_polling: ReadAgainPolling = ReadAgainPolling(
        deadline_polling=DeadlinePolling(monotonic=time.monotonic, sleep=sleep_for)
    )
    return PollingDatabaseWaiter(
        read_again_polling=read_again_polling,
        status_polling=StatusPolling(read_again_polling=read_again_polling),
        settings=database_settings,
        fields_repositories=fields_repositories_over(connection=connection),
    )


def test_a_deleted_database_is_gone_once_it_answers_404(
    connection: MagicMock, waiter: PollingDatabaseWaiter
) -> None:
    connection.send.side_effect = ClusterRejectedRequestError(
        message="gone", cluster_status_code=404, cluster_error_code="db_not_exist"
    )

    waiter.wait_for_pending_deletion(cluster=ADDRESS, uid=11, action_uid=None)

    connection.send.assert_called_once()


def test_a_rejection_not_safe_to_read_again_while_waiting_for_a_delete_is_raised(
    connection: MagicMock, waiter: PollingDatabaseWaiter
) -> None:
    connection.send.side_effect = ClusterRejectedRequestError(
        message="no", cluster_status_code=403, cluster_error_code=None
    )

    with pytest.raises(expected_exception=ClusterRejectedRequestError):
        waiter.wait_for_pending_deletion(cluster=ADDRESS, uid=11, action_uid=None)


def test_a_cluster_failure_while_waiting_for_a_delete_is_read_again(
    connection: MagicMock, waiter: PollingDatabaseWaiter
) -> None:
    connection.send.side_effect = [
        ClusterRejectedRequestError(message="failing over", cluster_status_code=503, cluster_error_code=None),
        ClusterRejectedRequestError(
            message="gone", cluster_status_code=404, cluster_error_code="db_not_exist"
        ),
    ]

    waiter.wait_for_pending_deletion(cluster=ADDRESS, uid=11, action_uid=None)

    assert connection.send.call_count == 2


def test_a_database_whose_creation_failed_stops_the_wait(
    connection: MagicMock, waiter: PollingDatabaseWaiter
) -> None:
    connection.send.return_value = answer(values={"status": "creation-failed"}, cluster_state_id=1)

    with pytest.raises(expected_exception=DatabaseCreationFailedError):
        waiter.wait_until_active(cluster=ADDRESS, uid=11)


def test_a_database_answer_without_a_status_is_unreadable(
    connection: MagicMock, waiter: PollingDatabaseWaiter
) -> None:
    connection.send.return_value = answer(values={}, cluster_state_id=1)

    with pytest.raises(expected_exception=UnreadableClusterResponseError):
        waiter.wait_until_active(cluster=ADDRESS, uid=11)


def test_a_database_that_stays_pending_times_out(
    connection: MagicMock, waiter: PollingDatabaseWaiter
) -> None:
    connection.send.return_value = answer(values={"status": "pending"}, cluster_state_id=1)

    with pytest.raises(expected_exception=DatabaseActivationTimeoutError):
        waiter.wait_until_active(cluster=ADDRESS, uid=11)


def test_a_database_that_becomes_active_ends_the_wait(
    connection: MagicMock, waiter: PollingDatabaseWaiter
) -> None:
    connection.send.side_effect = [
        answer(values={"status": "pending"}, cluster_state_id=1),
        answer(values={"status": "active"}, cluster_state_id=1),
    ]

    waiter.wait_until_active(cluster=ADDRESS, uid=11)

    assert connection.send.call_count == 2


def test_an_active_database_returns_the_whole_database_last_read(
    connection: MagicMock, waiter: PollingDatabaseWaiter
) -> None:
    active: dict[str, JsonValue] = {"status": "active", "uid": 11, "port": 12000}
    connection.send.return_value = answer(values=active, cluster_state_id=4)

    assert waiter.wait_until_active(cluster=ADDRESS, uid=11) == DatabaseFieldsSnapshot(
        values=DatabaseFields(status="active", uid=11), cluster_state_id=4
    )
