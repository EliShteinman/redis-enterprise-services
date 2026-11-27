import logging
from collections.abc import Callable

from pydantic import JsonValue

from redis_enterprise_services.cluster.bodies import STATUS_FIELD, required_string_field
from redis_enterprise_services.cluster.waiting.read_again_polling import ReadAgainPolling
from redis_enterprise_services.config.redis_api_settings import WaitSettings
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError

logger: logging.Logger = logging.getLogger(name=__name__)


class StatusPolling:
    def __init__(self, *, read_again_polling: ReadAgainPolling) -> None:
        self._read_again_polling: ReadAgainPolling = read_again_polling

    def wait_for[TRead](
        self,
        *,
        read: Callable[[], TRead],
        fields_of: Callable[[TRead], JsonValue],
        done_status: str,
        failed_statuses: frozenset[str],
        failed: Callable[[str, TRead], RedisEnterpriseServicesError],
        timed_out: Callable[[], RedisEnterpriseServicesError],
        subject: str,
        wait: WaitSettings,
    ) -> TRead:
        reads: list[TRead] = []

        def is_done() -> bool:
            current: TRead = read()
            reads.append(current)
            status: str = required_string_field(
                body=fields_of(current),
                name=STATUS_FIELD,
                missing_message=f"{subject} answered without {STATUS_FIELD}",
            )
            logger.debug(msg=f"{subject} is {status}")
            if status in failed_statuses:
                logger.warning(msg=f"{subject} ended as {status}")
                raise failed(status, current)
            return status == done_status

        if not self._read_again_polling.poll_until(is_done=is_done, wait=wait, subject=subject):
            raise timed_out()
        return reads[-1]
