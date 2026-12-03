import logging

from redis_enterprise_services.cluster.rejection_kind import is_gone, none_if_not_found
from redis_enterprise_services.consts.cluster_api import STATUS_FIELD
from redis_enterprise_services.consts.databases import DATABASE_BUSY_ERROR_CODE, DATABASE_DELETING_STATUS
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.cluster_objects import ClusterObject, DeletionStarted
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError
from redis_enterprise_services.resources.models import DeletedResource, DeleteResourceInput
from redis_enterprise_services.resources.resource_completion_waiter import ResourceCompletionWaiter
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.delete_resource import deleted

logger: logging.Logger = logging.getLogger(name=__name__)


class DeleteDatabaseStep(SagaStep[DeleteResourceInput, DeletedResource]):
    def __init__(
        self,
        *,
        repositories: ResourceRepositoryOpener[DatabaseToCreate],
        deletion_waiter: ResourceCompletionWaiter,
    ) -> None:
        self._repositories: ResourceRepositoryOpener[DatabaseToCreate] = repositories
        self._deletion_waiter: ResourceCompletionWaiter = deletion_waiter

    @property
    def kind(self) -> StepKind:
        return StepKind.PIVOT

    def execute(self, *, step_input: DeleteResourceInput, keep_result: KeepResult[DeletedResource]) -> None:
        repository: RestResourceRepository[DatabaseToCreate] = self._repositories.open(
            address=step_input.cluster
        )
        deletion: DeletionStarted | None = none_if_not_found(
            call=lambda: start_or_join_deletion(repository=repository, uid=step_input.uid)
        )
        if deletion is None:
            logger.info(msg=f"database {step_input.name} (uid {step_input.uid}) is already gone")
            keep_result(result=deleted(step_input=step_input, already_gone=True))
            return
        keep_result(result=deleted(step_input=step_input, already_gone=False))
        self._deletion_waiter.wait_for_pending_deletion(
            cluster=step_input.cluster, uid=step_input.uid, action_uid=None
        )

    def find_outcome(
        self,
        *,
        step_input: DeleteResourceInput,
        kept_result: DeletedResource | None,
        keep_result_if_none_kept: KeepResult[DeletedResource],
    ) -> DeletedResource | None:
        if kept_result is not None:
            self._deletion_waiter.wait_for_pending_deletion(
                cluster=step_input.cluster, uid=step_input.uid, action_uid=None
            )
            return kept_result
        repository: RestResourceRepository[DatabaseToCreate] = self._repositories.open(
            address=step_input.cluster
        )
        if not is_gone(call=lambda: repository.read(uid=step_input.uid)):
            return None
        found: DeletedResource = deleted(step_input=step_input, already_gone=False)
        keep_result_if_none_kept(result=found)
        return found

    def compensate(self, *, step_input: DeleteResourceInput, result: DeletedResource) -> None:
        logger.info(msg=f"a deletion is not undone: database {step_input.name} stays deleted")


def start_or_join_deletion(
    *, repository: RestResourceRepository[DatabaseToCreate], uid: int
) -> DeletionStarted:
    try:
        return repository.start_deletion(uid=uid)
    except ClusterRejectedRequestError as error:
        if error.cluster_error_code != DATABASE_BUSY_ERROR_CODE or not is_deleting(
            repository=repository, uid=uid
        ):
            raise
        logger.info(msg=f"database {uid} is already being deleted, waiting for it")
        return DeletionStarted(action_uid=None)


def is_deleting(*, repository: RestResourceRepository[DatabaseToCreate], uid: int) -> bool:
    database: ClusterObject = repository.read(uid=uid)
    return database.fields.get(STATUS_FIELD) == DATABASE_DELETING_STATUS
