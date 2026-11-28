import logging

from redis_enterprise_services.cluster.models import ClusterTarget
from redis_enterprise_services.cluster.rejection_kind import is_gone
from redis_enterprise_services.cluster.waiting.crdb_tasks import CrdbTasks
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import CrdbTaskFailedError

logger: logging.Logger = logging.getLogger(name=__name__)


class CrdbDeletion:
    def __init__(self, *, repository: RestCrdbRepository, crdb_tasks: CrdbTasks) -> None:
        self._repository: RestCrdbRepository = repository
        self._crdb_tasks: CrdbTasks = crdb_tasks

    def delete(self, *, coordinator: ClusterTarget, guid: str, task_id: str) -> bool:
        if self.is_gone(coordinator=coordinator, guid=guid):
            logger.info(msg=f"CRDB {guid} is already gone")
            return True
        if is_gone(
            call=lambda: self._crdb_tasks.send_or_join(
                send=lambda: self._repository.start_deletion(target=coordinator, guid=guid, task_id=task_id),
                task_id=task_id,
            )
        ):
            logger.info(msg=f"CRDB {guid} went away before its delete reached it")
            return True
        return self.wait_until_deleted(coordinator=coordinator, guid=guid, task_id=task_id)

    def wait_until_deleted(self, *, coordinator: ClusterTarget, guid: str, task_id: str) -> bool:
        try:
            self._crdb_tasks.wait_until_finished(target=coordinator, task_id=task_id)
        except CrdbTaskFailedError as failed:
            if not self._is_known_gone(coordinator=coordinator, guid=guid):
                raise failed
            logger.info(msg=f"CRDB delete task {task_id} failed because CRDB {guid} was already gone")
            return True
        return False

    def _is_known_gone(self, *, coordinator: ClusterTarget, guid: str) -> bool:
        try:
            return self.is_gone(coordinator=coordinator, guid=guid)
        except RedisEnterpriseServicesError as error:
            logger.warning(msg=f"CRDB {guid} cannot be read after its delete task failed: {error}")
            return False

    def is_gone(self, *, coordinator: ClusterTarget, guid: str) -> bool:
        return is_gone(call=lambda: self._repository.ensure_exists(target=coordinator, guid=guid))
