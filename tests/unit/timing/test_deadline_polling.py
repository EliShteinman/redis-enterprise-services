from datetime import timedelta

from redis_enterprise_services.timing.deadline_polling import DeadlinePolling


class FakeClock:
    def __init__(self) -> None:
        self.now: float = 0.0
        self.sleeps: list[timedelta] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, duration: timedelta) -> None:
        self.sleeps.append(duration)
        self.now += duration.total_seconds()


def test_polling_stops_at_the_deadline_and_never_sleeps_past_it() -> None:
    clock: FakeClock = FakeClock()

    done: bool = DeadlinePolling(monotonic=clock.monotonic, sleep=clock.sleep).poll_until(
        is_done=lambda: False, timeout=timedelta(seconds=5), poll_interval=timedelta(seconds=2)
    )

    assert (done, clock.sleeps) == (False, [timedelta(seconds=2), timedelta(seconds=2), timedelta(seconds=1)])


def test_polling_ends_true_once_done() -> None:
    clock: FakeClock = FakeClock()
    answers: list[bool] = [False, True]

    done: bool = DeadlinePolling(monotonic=clock.monotonic, sleep=clock.sleep).poll_until(
        is_done=lambda: answers.pop(0), timeout=timedelta(seconds=5), poll_interval=timedelta(seconds=2)
    )

    assert (done, clock.sleeps) == (True, [timedelta(seconds=2)])
