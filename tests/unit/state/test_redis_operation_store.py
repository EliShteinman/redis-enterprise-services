from datetime import timedelta
from unittest.mock import MagicMock, create_autospec

import pytest
from redis import Redis

from redis_enterprise_services.enums.errors import ErrorKind, PublicErrorCode
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.exceptions.operation import UnreadableOperationRecordError
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.state.redis_keys import RedisKeys
from redis_enterprise_services.state.redis_operation_store import RedisOperationStore

ERROR: PublicError = PublicError(
    code=PublicErrorCode.INTERNAL_ERROR, kind=ErrorKind.NEEDS_INVESTIGATION, message="internal error"
)
WITHOUT_ERROR: frozenset[OperationStatus] = frozenset({OperationStatus.RUNNING, OperationStatus.SUCCEEDED})


@pytest.mark.parametrize(
    argnames=("status", "ttl_argument", "tracked_argument"),
    argvalues=[
        (OperationStatus.SUCCEEDED, "600", "0"),
        (OperationStatus.REJECTED, "600", "0"),
        (OperationStatus.ROLLED_BACK, "600", "0"),
        (OperationStatus.RUNNING, "", "1"),
        (OperationStatus.REQUIRES_MANUAL_INTERVENTION, "", "0"),
    ],
)
def test_only_a_cleanly_ended_operation_expires_and_only_a_running_one_stays_open(
    status: OperationStatus, ttl_argument: str, tracked_argument: str, state_keys: RedisKeys
) -> None:
    client: MagicMock = create_autospec(spec=Redis, instance=True)
    save_script: MagicMock = MagicMock()
    client.register_script.side_effect = [MagicMock(), save_script]
    store: RedisOperationStore = RedisOperationStore(
        client=client,
        keys=state_keys,
        finished_ttl=timedelta(seconds=600),
        heartbeat_ttl=timedelta(seconds=60),
    )

    error: PublicError | None = None if status in WITHOUT_ERROR else ERROR
    store.save(operation=Operation(trace_id="trace-1", status=status, error=error))

    saved_args: list[str] = save_script.call_args.kwargs["args"]
    assert (saved_args[2], saved_args[3]) == (ttl_argument, tracked_argument)


def test_an_unreadable_operation_record_raises_a_project_error(state_keys: RedisKeys) -> None:
    client: MagicMock = create_autospec(spec=Redis, instance=True)
    client.get.return_value = '{"status": "unknown"}'
    store: RedisOperationStore = RedisOperationStore(
        client=client,
        keys=state_keys,
        finished_ttl=timedelta(seconds=600),
        heartbeat_ttl=timedelta(seconds=60),
    )

    with pytest.raises(expected_exception=UnreadableOperationRecordError):
        store.find(trace_id="trace-1")
