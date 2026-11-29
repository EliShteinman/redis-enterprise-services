from datetime import timedelta
from unittest.mock import MagicMock, create_autospec

import pytest
from redis import Redis

from redis_enterprise_services.config.service.state_settings import LockSettings
from redis_enterprise_services.exceptions.saga import ResourcesLockedError
from redis_enterprise_services.state.redis_keys import RedisKeys
from redis_enterprise_services.state.redis_saga_lock import RedisSagaLock
from redis_enterprise_services.timing.deadline_polling import DeadlinePolling

SETTINGS: LockSettings = LockSettings(wait_timeout=timedelta(seconds=10), poll_interval=timedelta(seconds=2))


class ManualClock:
    def __init__(self) -> None:
        self.time: float = 0

    def monotonic(self) -> float:
        return self.time

    def sleep(self, duration: timedelta) -> None:
        self.time += duration.total_seconds()


def lock_with(*, acquire_all_or_return_holder: MagicMock, keys: RedisKeys) -> RedisSagaLock:
    client: MagicMock = create_autospec(spec=Redis, instance=True)
    client.register_script.side_effect = [acquire_all_or_return_holder, MagicMock()]
    clock: ManualClock = ManualClock()
    return RedisSagaLock(
        client=client,
        keys=keys,
        settings=SETTINGS,
        deadline_polling=DeadlinePolling(monotonic=clock.monotonic, sleep=clock.sleep),
    )


def test_a_lock_released_while_waiting_is_taken(state_keys: RedisKeys) -> None:
    acquire_all_or_return_holder: MagicMock = MagicMock(side_effect=["other-saga", None])

    lock_with(acquire_all_or_return_holder=acquire_all_or_return_holder, keys=state_keys).acquire(
        lock_keys=["cluster1/db1"], owner="trace-1"
    )

    assert acquire_all_or_return_holder.call_count == 2


def test_a_lock_still_held_after_the_wait_timeout_is_refused(state_keys: RedisKeys) -> None:
    with pytest.raises(expected_exception=ResourcesLockedError):
        lock_with(
            acquire_all_or_return_holder=MagicMock(side_effect=["other-saga"] * 10), keys=state_keys
        ).acquire(lock_keys=["cluster1/db1"], owner="trace-1")
