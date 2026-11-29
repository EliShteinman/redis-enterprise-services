import logging

from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.cluster.models import ClusterTarget
from redis_enterprise_services.cluster.rejection_kind import is_gone, none_if_not_found
from redis_enterprise_services.config.redis_api.redis_api_settings import DatabaseSettings
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.databases.polling_database_waiter import PollingDatabaseWaiter
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError
from redis_enterprise_services.resources.models import (
    ClusterObject,
    DeletedResource,
    DeleteResourceInput,
    DeletionStarted,
)
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.delete_resource import deleted

logger: logging.Logger = logging.getLogger(name=__name__)


class DeleteDatabaseStep(SagaStep[DeleteResourceInput, DeletedResource]):
    def __init__(
        self,
        *,
        repository: RestResourceRepository[NewDatabase],
        deletion_waiter: PollingDatabaseWaiter,
        target_resolver: ClusterTargetResolver,
        settings: DatabaseSettings,
        status_field: str,
    ) -> None:
        self._repository: RestResourceRepository[NewDatabase] = repository
        self._deleting_status: str = settings.deleting_status
        self._busy_error_code: str = settings.busy_error_code
        self._status_field: str = status_field
        self._deletion_waiter: PollingDatabaseWaiter = deletion_waiter
        self._target_resolver: ClusterTargetResolver = target_resolver

    @property
    def kind(self) -> StepKind:
        return StepKind.PIVOT

    def execute(self, *, step_input: DeleteResourceInput, keep_result: KeepResult[DeletedResource]) -> None:
        target: ClusterTarget = self._target_resolver.target_for(address=step_input.cluster)
        deletion: DeletionStarted | None = none_if_not_found(
            call=lambda: self._start_or_join_deletion(target=target, uid=step_input.uid)
        )
        if deletion is None:
            logger.info(msg=f"database {step_input.name} (uid {step_input.uid}) is already gone")
            keep_result(result=deleted(step_input=step_input, already_gone=True))
            return
        keep_result(result=deleted(step_input=step_input, already_gone=False))
        self._deletion_waiter.wait_for_pending_deletion(target=target, uid=step_input.uid, action_uid=None)

    def find_outcome(
        self,
        *,
        step_input: DeleteResourceInput,
        kept_result: DeletedResource | None,
        keep_result_if_none_kept: KeepResult[DeletedResource],
    ) -> DeletedResource | None:
        target: ClusterTarget = self._target_resolver.target_for(address=step_input.cluster)
        if kept_result is not None:
            self._deletion_waiter.wait_for_pending_deletion(
                target=target, uid=step_input.uid, action_uid=None
            )
            return kept_result
        if not is_gone(call=lambda: self._repository.read_created(target=target, uid=step_input.uid)):
            return None
        found: DeletedResource = deleted(step_input=step_input, already_gone=False)
        keep_result_if_none_kept(result=found)
        return found

    def _start_or_join_deletion(self, *, target: ClusterTarget, uid: int) -> DeletionStarted:
        try:
            return self._repository.start_deletion(target=target, uid=uid)
        except ClusterRejectedRequestError as error:
            if error.cluster_error_code != self._busy_error_code or not self._is_deleting(
                target=target, uid=uid
            ):
                raise
            logger.info(msg=f"database {uid} is already being deleted, waiting for it")
            return DeletionStarted(action_uid=None)

    def _is_deleting(self, *, target: ClusterTarget, uid: int) -> bool:
        database: ClusterObject = self._repository.read_created(target=target, uid=uid)
        return database.fields.get(self._status_field) == self._deleting_status

    def compensate(self, *, step_input: DeleteResourceInput, result: DeletedResource) -> None:
        logger.info(msg=f"a deletion is not undone: database {step_input.name} stays deleted")
