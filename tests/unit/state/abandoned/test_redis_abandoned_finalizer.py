from datetime import timedelta
from unittest.mock import MagicMock, create_autospec

import pytest
from redis import Redis

from redis_enterprise_services.enums.errors import ErrorKind, PublicErrorCode
from redis_enterprise_services.enums.operation import FinalizeAbandonedResult, OperationStatus
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.recovery.abandoned_finalization import AbandonedFinalization
from redis_enterprise_services.state.abandoned.redis_abandoned_finalizer import RedisAbandonedFinalizer
from redis_enterprise_services.state.redis_keys import RedisKeys

HELD_LOCK_KEYS: set[str] = {"res:lock:b", "res:lock:a"}
KEYS_BEFORE_THE_LOCK_KEYS: int = 5


def finalization(*, releases_locks: bool) -> AbandonedFinalization:
    return AbandonedFinalization(
        operation=Operation.failed(
            trace_id="trace-1",
            status=OperationStatus.REQUIRES_MANUAL_INTERVENTION,
            error=PublicError(
                code=PublicErrorCode.INTERNAL_ERROR, kind=ErrorKind.NEEDS_INVESTIGATION, message="stopped"
            ),
        ),
        expected_saga=None,
        interrupted_saga=None,
        releases_locks=releases_locks,
    )


@pytest.fixture
def script() -> MagicMock:
    return MagicMock(return_value=FinalizeAbandonedResult.FINALIZED.value)


@pytest.fixture
def finalizer(script: MagicMock, state_keys: RedisKeys) -> RedisAbandonedFinalizer:
    client: MagicMock = create_autospec(spec=Redis, instance=True)
    client.register_script.return_value = script
    client.smembers.return_value = HELD_LOCK_KEYS
    return RedisAbandonedFinalizer(client=client, keys=state_keys, finished_record_ttl=timedelta(seconds=600))


@pytest.mark.parametrize(
    argnames=("releases_locks", "lock_keys"),
    argvalues=[(True, sorted(HELD_LOCK_KEYS)), (False, [])],
)
def test_only_a_finalization_that_releases_locks_passes_the_held_lock_keys(
    finalizer: RedisAbandonedFinalizer, script: MagicMock, releases_locks: bool, lock_keys: list[str]
) -> None:
    finalizer.finalize_if_still_abandoned(finalization=finalization(releases_locks=releases_locks))

    assert script.call_args.kwargs["keys"][KEYS_BEFORE_THE_LOCK_KEYS:] == lock_keys
