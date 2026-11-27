import logging
from collections.abc import Callable
from datetime import timedelta
from threading import Event, Thread

logger: logging.Logger = logging.getLogger(name=__name__)


class PeriodicThread:
    def __init__(self, *, name: str, interval: timedelta, task: Callable[[], None]) -> None:
        self._name: str = name
        self._interval: timedelta = interval
        self._task: Callable[[], None] = task
        self._stop_requested: Event = Event()
        self._thread: Thread = Thread(target=self._run_every_interval_until_stopped, name=name, daemon=True)

    def start(self) -> None:
        self._thread.start()
        logger.info(msg=f"{self._name} runs every {self._interval}")

    def stop(self) -> None:
        if self._thread.ident is None:
            logger.info(msg=f"{self._name} never started")
            return
        self._stop_requested.set()
        self._thread.join()
        logger.info(msg=f"{self._name} stopped")

    def _run_every_interval_until_stopped(self) -> None:
        while not self._stop_requested.wait(timeout=self._interval.total_seconds()):
            self._run_once_surviving_failure()

    def _run_once_surviving_failure(self) -> None:
        try:
            self._task()
        except Exception:
            logger.exception(msg=f"{self._name} failed, it runs again in {self._interval}")
