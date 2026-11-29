from collections.abc import Iterator

from redis_enterprise_services.config.service.saga_settings import RetrySettings
from redis_enterprise_services.timing.sleep import Sleep


def paced_attempts(*, retry: RetrySettings, sleep: Sleep) -> Iterator[int]:
    for attempt in range(1, retry.attempts + 1):
        yield attempt
        if attempt < retry.attempts:
            sleep(retry.backoff_step * attempt)
