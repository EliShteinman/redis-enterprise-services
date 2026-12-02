import logging

from redis_enterprise_services.cluster.bodies import required_string_field
from redis_enterprise_services.cluster.waiting.read_again_polling import ReadAgainPolling
from redis_enterprise_services.cluster.waiting.watched import Watched
from redis_enterprise_services.consts.cluster_api import STATUS_FIELD

logger: logging.Logger = logging.getLogger(name=__name__)


class StatusCheck[TRead]:
    def __init__(self, *, watched: Watched[TRead]) -> None:
        self._watched: Watched[TRead] = watched
        self._reads: list[TRead] = []

    @property
    def last_read(self) -> TRead:
        return self._reads[-1]

    def is_done(self) -> bool:
        status: str = self._read_status()
        if status in self._watched.failed_statuses:
            logger.warning(msg=f"{self._watched.subject} ended as {status}")
            raise self._watched.failure_error(status=status, last_read=self.last_read)
        return status == self._watched.done_status

    def _read_status(self) -> str:
        self._reads.append(self._watched.read())
        status: str = required_string_field(
            body=self._watched.fields_of(self.last_read),
            name=STATUS_FIELD,
            missing_message=f"{self._watched.subject} answered without {STATUS_FIELD}",
        )
        logger.debug(msg=f"{self._watched.subject} is {status}")
        return status


class StatusPolling:
    def __init__(self, *, read_again_polling: ReadAgainPolling) -> None:
        self._read_again_polling: ReadAgainPolling = read_again_polling

    def wait_for[TRead](self, *, watched: Watched[TRead]) -> TRead:
        check: StatusCheck[TRead] = StatusCheck(watched=watched)
        if not self._read_again_polling.poll_until(
            is_done=check.is_done, wait=watched.wait, subject=watched.subject
        ):
            raise watched.timeout_error()
        return check.last_read
