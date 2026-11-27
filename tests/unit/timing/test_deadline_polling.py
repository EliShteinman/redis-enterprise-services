from datetime import timedelta

from redis_enterprise_services.timing.deadline_polling import time_left


def test_the_time_left_is_negative_after_the_deadline() -> None:
    assert time_left(now=12.0, deadline=10.0) == timedelta(seconds=-2)
