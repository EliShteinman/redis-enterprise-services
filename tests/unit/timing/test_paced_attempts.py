from datetime import timedelta
from unittest.mock import MagicMock, call

from redis_enterprise_services.config.service.saga_settings import RetrySettings
from redis_enterprise_services.timing.paced_attempts import paced_attempts


def test_the_wait_grows_between_attempts_and_none_follows_the_last() -> None:
    sleep: MagicMock = MagicMock()

    list(paced_attempts(retry=RetrySettings(attempts=3, backoff_step=timedelta(seconds=2)), sleep=sleep))

    assert sleep.call_args_list == [call(timedelta(seconds=2)), call(timedelta(seconds=4))]
