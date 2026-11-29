import logging
from collections.abc import Callable

from redis_enterprise_services.cluster.rejection_kind import is_safe_to_read_again
from redis_enterprise_services.config.redis_api.redis_api_settings import ClusterApiSettings, WaitSettings
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.timing.deadline_polling import DeadlinePolling

logger: logging.Logger = logging.getLogger(name=__name__)


class ReadAgainPolling:
    def __init__(self, *, deadline_polling: DeadlinePolling, cluster_api: ClusterApiSettings) -> None:
        self._deadline_polling: DeadlinePolling = deadline_polling
        self._transient_codes: frozenset[str] = cluster_api.transient_error_codes

    def poll_until(self, *, is_done: Callable[[], bool], wait: WaitSettings, subject: str) -> bool:
        read_errors: list[RedisEnterpriseServicesError] = []
        reads_succeeded: list[bool] = []

        def is_done_reading_again_on_safe_errors() -> bool:
            try:
                done: bool = is_done()
            except RedisEnterpriseServicesError as error:
                if not is_safe_to_read_again(error=error, transient_codes=self._transient_codes):
                    raise
                logger.warning(msg=f"reading {subject} failed, it is read again: {error.coded_message()}")
                read_errors.append(error)
                return False
            reads_succeeded.append(True)
            return done

        done: bool = self._deadline_polling.poll_until(
            is_done=is_done_reading_again_on_safe_errors,
            timeout=wait.timeout,
            poll_interval=wait.poll_interval,
        )
        if not done and not reads_succeeded and read_errors:
            logger.warning(msg=f"no read of {subject} succeeded in time, its last read error is reported")
            raise read_errors[-1]
        return done
