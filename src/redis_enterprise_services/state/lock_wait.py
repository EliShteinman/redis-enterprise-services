import logging
from collections.abc import Callable

logger: logging.Logger = logging.getLogger(name=__name__)


class LockWait:
    def __init__(self, *, lock_keys: list[str], try_acquire: Callable[[], str | None]) -> None:
        self._lock_keys: list[str] = lock_keys
        self._try_acquire: Callable[[], str | None] = try_acquire
        self.last_holder: str | None = None

    def acquired_now(self) -> bool:
        holder: str | None = self._try_acquire()
        if holder is None:
            return True
        if self.last_holder is None:
            logger.warning(msg=f"{self._lock_keys} locked by {holder}, waiting")
        self.last_holder = holder
        return False
