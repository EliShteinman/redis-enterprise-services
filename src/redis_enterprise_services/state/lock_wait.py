import logging
from collections.abc import Callable

logger: logging.Logger = logging.getLogger(name=__name__)


class LockWait:
    def __init__(self, *, lock_keys: list[str], other_holder_after_try: Callable[[], str | None]) -> None:
        self._lock_keys: list[str] = lock_keys
        self._other_holder_after_try: Callable[[], str | None] = other_holder_after_try
        self._waiting_logged: bool = False
        self.last_holder: str | None = None

    def try_acquire(self) -> bool:
        match self._other_holder_after_try():
            case None:
                return True
            case str() as holder:
                self._note_waiting_for(holder=holder)
                return False

    def _note_waiting_for(self, *, holder: str) -> None:
        if not self._waiting_logged:
            logger.warning(msg=f"{self._lock_keys} locked by {holder}, waiting")
            self._waiting_logged = True
        self.last_holder = holder
