import logging
from collections.abc import Callable

from redis_enterprise_services.cluster.rejection_kind import is_safe_to_read_again
from redis_enterprise_services.config.redis_api.redis_api_settings import WaitSettings
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.timing.deadline_polling import DeadlinePolling

logger: logging.Logger = logging.getLogger(name=__name__)


class ReadAttempts:
    def __init__(self, *, is_done: Callable[[], bool], subject: str) -> None:
        self._is_done: Callable[[], bool] = is_done
        self._subject: str = subject
        self._last_error: RedisEnterpriseServicesError | None = None
        self._any_read_succeeded: bool = False

    def is_done(self) -> bool:
        try:
            done: bool = self._is_done()
        except RedisEnterpriseServicesError as error:
            return self._after_failed_read(error=error)
        self._any_read_succeeded = True
        return done

    def error_to_report(self) -> RedisEnterpriseServicesError | None:
        return self._last_error if not self._any_read_succeeded else None

    def _after_failed_read(self, *, error: RedisEnterpriseServicesError) -> bool:
        if not is_safe_to_read_again(error=error):
            raise error
        logger.warning(msg=f"reading {self._subject} failed, it is read again: {error.coded_message()}")
        self._last_error = error
        return False


class ReadAgainPolling:
    def __init__(self, *, deadline_polling: DeadlinePolling) -> None:
        self._deadline_polling: DeadlinePolling = deadline_polling

    def poll_until(self, *, is_done: Callable[[], bool], wait: WaitSettings, subject: str) -> bool:
        attempts: ReadAttempts = ReadAttempts(is_done=is_done, subject=subject)
        done: bool = self._deadline_polling.poll_until(
            is_done=attempts.is_done, timeout=wait.timeout, poll_interval=wait.poll_interval
        )
        error: RedisEnterpriseServicesError | None = attempts.error_to_report()
        if not done and error is not None:
            logger.warning(msg=f"no read of {subject} succeeded in time, its last read error is reported")
            raise error
        return done
