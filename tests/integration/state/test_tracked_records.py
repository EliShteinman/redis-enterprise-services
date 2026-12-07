import pytest
from redis import Redis

from redis_enterprise_services.config.service.liveness_settings import LivenessSettings
from redis_enterprise_services.config.service.state_settings import StateSettings
from redis_enterprise_services.enums.errors import ErrorKind, PublicErrorCode
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.state.redis_keys import RedisKeys
from redis_enterprise_services.state.redis_operation_store import RedisOperationStore


@pytest.fixture
def store(client: Redis, keys: RedisKeys, state_settings: StateSettings) -> RedisOperationStore:
    return RedisOperationStore(
        client=client,
        keys=keys,
        finished_record_ttl=state_settings.finished_ttl,
        heartbeat_ttl=LivenessSettings.load().heartbeat_ttl,
    )


def running(trace_id: str) -> Operation:
    return Operation(trace_id=trace_id, status=OperationStatus.RUNNING)


def is_open(client: Redis, keys: RedisKeys, trace_id: str) -> bool:
    return bool(client.sismember(keys.open_trace_ids(), trace_id))


def test_a_new_operation_starts_with_a_heartbeat(
    client: Redis, keys: RedisKeys, store: RedisOperationStore, trace_id: str
) -> None:
    store.create_if_absent(operation=running(trace_id))

    assert client.ttl(keys.heartbeat(trace_id=trace_id)) > 0


def test_a_new_operation_is_open(
    client: Redis, keys: RedisKeys, store: RedisOperationStore, trace_id: str
) -> None:
    store.create_if_absent(operation=running(trace_id))

    assert is_open(client, keys, trace_id)


def test_an_existing_operation_is_returned_instead_of_created(
    store: RedisOperationStore, trace_id: str
) -> None:
    store.create_if_absent(operation=running(trace_id))

    assert store.create_if_absent(operation=running(trace_id)) == running(trace_id)


def test_a_cleanly_ended_operation_expires_and_leaves_the_open_set(
    client: Redis, keys: RedisKeys, store: RedisOperationStore, trace_id: str
) -> None:
    store.create_if_absent(operation=running(trace_id))

    store.save(operation=Operation(trace_id=trace_id, status=OperationStatus.SUCCEEDED))

    assert (
        is_open(client, keys, trace_id),
        client.ttl(keys.operation(trace_id=trace_id)) > 0,
    ) == (
        False,
        True,
    )


def test_a_running_operation_stays_open_without_expiry(
    client: Redis, keys: RedisKeys, store: RedisOperationStore, trace_id: str
) -> None:
    store.save(operation=running(trace_id))

    assert (is_open(client, keys, trace_id), client.ttl(keys.operation(trace_id=trace_id))) == (True, -1)


def test_an_operation_that_needs_manual_intervention_leaves_the_open_set_and_stays_without_expiry(
    client: Redis, keys: RedisKeys, store: RedisOperationStore, trace_id: str
) -> None:
    store.create_if_absent(operation=running(trace_id))

    store.save(
        operation=Operation.failed(
            trace_id=trace_id,
            status=OperationStatus.REQUIRES_MANUAL_INTERVENTION,
            error=PublicError(
                code=PublicErrorCode.INTERNAL_ERROR,
                kind=ErrorKind.NEEDS_INVESTIGATION,
                message="internal error",
            ),
        )
    )

    assert (is_open(client, keys, trace_id), client.ttl(keys.operation(trace_id=trace_id))) == (False, -1)
