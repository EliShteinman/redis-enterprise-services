from collections.abc import Callable
from datetime import timedelta

from redis_enterprise_services.timing.sleep import Monotonic, Sleep

NO_TIME: timedelta = timedelta(0)


class DeadlinePolling:
    def __init__(self, *, monotonic: Monotonic, sleep: Sleep) -> None:
        self._monotonic: Monotonic = monotonic
        self._sleep: Sleep = sleep

    def poll_until(
        self, *, is_done: Callable[[], bool], timeout: timedelta, poll_interval: timedelta
    ) -> bool:
        deadline: float = self._monotonic() + timeout.total_seconds()
        while not is_done():
            left: timedelta = time_left(now=self._monotonic(), deadline=deadline)
            if left <= NO_TIME:
                return False
            self._sleep(min(poll_interval, left))
        return True


def time_left(*, now: float, deadline: float) -> timedelta:
    return timedelta(seconds=deadline - now)
