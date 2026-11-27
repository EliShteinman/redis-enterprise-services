import time
from collections.abc import Callable
from datetime import timedelta

type Sleep = Callable[[timedelta], None]
type Monotonic = Callable[[], float]


def sleep_for(duration: timedelta) -> None:
    time.sleep(duration.total_seconds())
