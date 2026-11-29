from unittest.mock import MagicMock, create_autospec

import pytest

from redis_enterprise_services.background.thread_pool_task_runner import ThreadPoolTaskRunner
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.exceptions.planning import InvalidNameError
from redis_enterprise_services.liveness.in_process_operation_heartbeats import InProcessOperationHeartbeats
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.operation_starter import OperationStarter
from redis_enterprise_services.operations.operation_store import OperationStore
from redis_enterprise_services.operations.prepared_run import PreparedRun

RUNNING_OPERATION: Operation = Operation(trace_id="trace-1")


class OperationStarterHarness:
    def __init__(self, *, errors: ErrorSettings) -> None:
        self.store: MagicMock = create_autospec(spec=OperationStore, instance=True)
        self.store.find.return_value = None
        self.store.create_if_absent.return_value = None
        self.task_runner: MagicMock = create_autospec(spec=ThreadPoolTaskRunner, instance=True)
        self.operation_heartbeats: MagicMock = create_autospec(
            spec=InProcessOperationHeartbeats, instance=True
        )
        self.prepare_run: MagicMock = MagicMock(
            return_value=PreparedRun(task_name="creating orders", task=lambda: None)
        )
        self.operation_starter: OperationStarter = OperationStarter(
            store=self.store,
            task_runner=self.task_runner,
            operation_heartbeats=self.operation_heartbeats,
            errors=errors,
        )

    def start_once(self) -> None:
        self.operation_starter.start_once(trace_id="trace-1", prepare_run=self.prepare_run)


def test_a_new_operation_is_started_before_it_is_submitted(error_settings: ErrorSettings) -> None:
    harness: OperationStarterHarness = OperationStarterHarness(errors=error_settings)
    calls: MagicMock = MagicMock()
    calls.attach_mock(mock=harness.store.create_if_absent, attribute="create_if_absent")
    calls.attach_mock(mock=harness.task_runner.submit, attribute="submit")

    harness.start_once()

    assert [(name, kwargs.get("operation")) for name, _, kwargs in calls.mock_calls] == [
        ("create_if_absent", RUNNING_OPERATION),
        ("submit", None),
    ]


def test_a_known_trace_starts_nothing_and_is_not_prepared(error_settings: ErrorSettings) -> None:
    harness: OperationStarterHarness = OperationStarterHarness(errors=error_settings)
    harness.store.find.return_value = RUNNING_OPERATION

    harness.start_once()

    assert (harness.prepare_run.called, harness.store.create_if_absent.called) == (False, False)


def test_an_operation_started_meanwhile_is_not_submitted(error_settings: ErrorSettings) -> None:
    harness: OperationStarterHarness = OperationStarterHarness(errors=error_settings)
    harness.store.create_if_absent.return_value = RUNNING_OPERATION

    harness.start_once()

    assert not harness.task_runner.submit.called


def test_a_request_that_fails_its_preparation_starts_nothing(error_settings: ErrorSettings) -> None:
    harness: OperationStarterHarness = OperationStarterHarness(errors=error_settings)
    harness.prepare_run.side_effect = InvalidNameError(message="bad name")

    with pytest.raises(expected_exception=InvalidNameError):
        harness.start_once()

    assert not harness.store.create_if_absent.called


def test_a_failed_submit_stores_the_operation_as_rejected(error_settings: ErrorSettings) -> None:
    harness: OperationStarterHarness = OperationStarterHarness(errors=error_settings)
    harness.task_runner.submit.side_effect = RuntimeError("cannot schedule new futures after shutdown")

    with pytest.raises(expected_exception=RuntimeError):
        harness.start_once()

    saved_operation: Operation = harness.store.save.call_args.kwargs["operation"]
    assert (saved_operation.status, saved_operation.error and saved_operation.error.code) == (
        OperationStatus.REJECTED,
        "internal_error",
    )


def test_an_operation_cancelled_while_it_was_queued_is_stored_as_rejected(
    error_settings: ErrorSettings,
) -> None:
    harness: OperationStarterHarness = OperationStarterHarness(errors=error_settings)
    harness.start_once()

    harness.task_runner.submit.call_args.kwargs["on_cancelled"]()

    saved_operation: Operation = harness.store.save.call_args.kwargs["operation"]
    assert (saved_operation.status, saved_operation.error and saved_operation.error.code) == (
        OperationStatus.REJECTED,
        "internal_error",
    )


def test_a_started_operation_is_tracked_before_it_is_submitted(error_settings: ErrorSettings) -> None:
    harness: OperationStarterHarness = OperationStarterHarness(errors=error_settings)
    calls: MagicMock = MagicMock()
    calls.attach_mock(mock=harness.operation_heartbeats.track, attribute="track")
    calls.attach_mock(mock=harness.task_runner.submit, attribute="submit")

    harness.start_once()

    assert [name for name, _, _ in calls.mock_calls] == ["track", "submit"]


def test_an_operation_started_meanwhile_is_not_tracked(error_settings: ErrorSettings) -> None:
    harness: OperationStarterHarness = OperationStarterHarness(errors=error_settings)
    harness.store.create_if_absent.return_value = RUNNING_OPERATION

    harness.start_once()

    assert not harness.operation_heartbeats.track.called


def test_a_failed_submit_stops_the_heartbeat(error_settings: ErrorSettings) -> None:
    harness: OperationStarterHarness = OperationStarterHarness(errors=error_settings)
    harness.task_runner.submit.side_effect = RuntimeError("cannot schedule new futures after shutdown")

    with pytest.raises(expected_exception=RuntimeError):
        harness.start_once()

    harness.operation_heartbeats.stop_heartbeat.assert_called_once_with(trace_id="trace-1")
