import logging
from time import monotonic
from typing import cast

from pydantic import TypeAdapter
from redis import Redis

from redis_enterprise_services.config.service.state_settings import LockSettings
from redis_enterprise_services.enums.measured_result import LockResult
from redis_enterprise_services.exceptions.saga import ResourcesLockedError
from redis_enterprise_services.saga.contract.saga_lock import SagaLock
from redis_enterprise_services.state.lock_wait import LockWait
from redis_enterprise_services.state.redis_keys import RedisKeys
from redis_enterprise_services.state.script_calls.acquire_all_or_return_holder_call import (
    AcquireAllOrReturnHolderCall,
)
from redis_enterprise_services.state.script_calls.release_owned_call import ReleaseOwnedCall
from redis_enterprise_services.state.script_runner.lua_script_runner import LuaScriptRunner
from redis_enterprise_services.telemetry.service_metrics import count_lock_wait
from redis_enterprise_services.timing.deadline_polling import DeadlinePolling

logger: logging.Logger = logging.getLogger(name=__name__)


class RedisSagaLock(SagaLock):
    def __init__(
        self, *, client: Redis, keys: RedisKeys, settings: LockSettings, deadline_polling: DeadlinePolling
    ) -> None:
        self._client: Redis = client
        self._keys: RedisKeys = keys
        self._settings: LockSettings = settings
        self._deadline_polling: DeadlinePolling = deadline_polling
        self._acquire_all_or_return_holder: LuaScriptRunner[AcquireAllOrReturnHolderCall, str | None] = (
            LuaScriptRunner(
                client=client,
                call_type=AcquireAllOrReturnHolderCall,
                result=TypeAdapter[str | None](str | None),
            )
        )
        self._release_owned: LuaScriptRunner[ReleaseOwnedCall, int] = LuaScriptRunner(
            client=client, call_type=ReleaseOwnedCall, result=TypeAdapter(int)
        )

    def acquire(self, *, lock_keys: list[str], owner: str) -> None:
        started_at: float = monotonic()
        wait: LockWait = LockWait(
            lock_keys=lock_keys,
            other_holder_after_try=lambda: self._try_acquire(lock_keys=lock_keys, owner=owner),
        )
        if not self._deadline_polling.poll_until(
            is_done=wait.try_acquire,
            timeout=self._settings.wait_timeout,
            poll_interval=self._settings.poll_interval,
        ):
            count_lock_wait(result=LockResult.STILL_LOCKED, seconds=monotonic() - started_at)
            logger.error(msg=f"{lock_keys} still locked by {wait.last_holder}")
            raise ResourcesLockedError(message=f"{lock_keys} locked by {wait.last_holder}")
        count_lock_wait(result=LockResult.ACQUIRED, seconds=monotonic() - started_at)
        logger.info(msg=f"{lock_keys} locked by {owner}")

    def raise_unless_held(self, *, lock_keys: list[str], owner: str) -> None:
        holders: list[str | None] = self._holders(lock_keys=lock_keys)
        if not all_held_by(holders=holders, owner=owner):
            logger.error(msg=f"{lock_keys} are no longer held by {owner}: {holders}")
            raise ResourcesLockedError(message=f"{lock_keys} are no longer held by {owner}")

    def release(self, *, lock_keys: list[str], owner: str) -> None:
        released: int = self._release_owned.run(
            call=ReleaseOwnedCall(
                held_locks_key=self._keys.held_locks(owner=owner),
                lock_keys=self._lock_keys(lock_keys=lock_keys),
                owner=owner,
            )
        )
        logger.info(msg=f"{released} of {lock_keys} released by {owner}")

    def _holders(self, *, lock_keys: list[str]) -> list[str | None]:
        return cast(list[str | None], self._client.mget(keys=self._lock_keys(lock_keys=lock_keys)))

    def _try_acquire(self, *, lock_keys: list[str], owner: str) -> str | None:
        return self._acquire_all_or_return_holder.run(
            call=AcquireAllOrReturnHolderCall(
                held_locks_key=self._keys.held_locks(owner=owner),
                lock_keys=self._lock_keys(lock_keys=lock_keys),
                owner=owner,
            )
        )

    def _lock_keys(self, *, lock_keys: list[str]) -> list[str]:
        return [self._keys.lock(lock_key=key) for key in lock_keys]


def all_held_by(*, holders: list[str | None], owner: str) -> bool:
    return all(holder == owner for holder in holders)
