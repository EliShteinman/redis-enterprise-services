from datetime import timedelta
from unittest.mock import MagicMock, create_autospec

import pytest
from redis import Redis

from redis_enterprise_services.enums.errors import ErrorKind, PublicErrorCode
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.enums.redis_script import ScriptValueRole
from redis_enterprise_services.enums.redis_set import SetMembershipCommand
from redis_enterprise_services.exceptions.operation import UnreadableOperationRecordError
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.state.redis_keys import RedisKeys
from redis_enterprise_services.state.redis_operation_store import RedisOperationStore
from redis_enterprise_services.state.script_calls.save_operation_call import SaveOperationCall

ERROR: PublicError = PublicError(
    code=PublicErrorCode.INTERNAL_ERROR, kind=ErrorKind.NEEDS_INVESTIGATION, message="internal error"
)
WITHOUT_ERROR: frozenset[OperationStatus] = frozenset({OperationStatus.RUNNING, OperationStatus.SUCCEEDED})


EXPIRES_AFTER_600_SECONDS: str = '["EX", "600"]'
NO_EXPIRY: str = "[]"


def save_argument(*, save_script: MagicMock, name: str) -> str:
    argument_names: list[str] = [
        field_name
        for field_name, field in SaveOperationCall.model_fields.items()
        if ScriptValueRole.ARGUMENT in field.metadata
    ]
    return save_script.call_args.kwargs["args"][argument_names.index(name)]


@pytest.mark.parametrize(
    argnames=("status", "operation_expiry", "open_set_command"),
    argvalues=[
        (OperationStatus.SUCCEEDED, EXPIRES_AFTER_600_SECONDS, SetMembershipCommand.REMOVE),
        (OperationStatus.REJECTED, EXPIRES_AFTER_600_SECONDS, SetMembershipCommand.REMOVE),
        (OperationStatus.ROLLED_BACK, EXPIRES_AFTER_600_SECONDS, SetMembershipCommand.REMOVE),
        (OperationStatus.RUNNING, NO_EXPIRY, SetMembershipCommand.ADD),
        (OperationStatus.REQUIRES_MANUAL_INTERVENTION, NO_EXPIRY, SetMembershipCommand.REMOVE),
    ],
)
def test_only_a_cleanly_ended_operation_expires_and_only_a_running_one_stays_open(
    status: OperationStatus,
    operation_expiry: str,
    open_set_command: SetMembershipCommand,
    state_keys: RedisKeys,
) -> None:
    client: MagicMock = create_autospec(spec=Redis, instance=True)
    save_script: MagicMock = MagicMock(return_value=1)
    client.register_script.side_effect = [MagicMock(), save_script]
    store: RedisOperationStore = RedisOperationStore(
        client=client,
        keys=state_keys,
        finished_record_ttl=timedelta(seconds=600),
        heartbeat_ttl=timedelta(seconds=60),
    )

    error: PublicError | None = None if status in WITHOUT_ERROR else ERROR
    store.save(operation=Operation(trace_id="trace-1", status=status, error=error))

    assert (
        save_argument(save_script=save_script, name="operation_expiry"),
        save_argument(save_script=save_script, name="open_set_command"),
    ) == (operation_expiry, open_set_command)


def test_an_unreadable_operation_record_raises_a_project_error(state_keys: RedisKeys) -> None:
    client: MagicMock = create_autospec(spec=Redis, instance=True)
    client.get.return_value = '{"status": "unknown"}'
    store: RedisOperationStore = RedisOperationStore(
        client=client,
        keys=state_keys,
        finished_record_ttl=timedelta(seconds=600),
        heartbeat_ttl=timedelta(seconds=60),
    )

    with pytest.raises(expected_exception=UnreadableOperationRecordError):
        store.find(trace_id="trace-1")
