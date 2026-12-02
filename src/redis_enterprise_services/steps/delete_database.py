import logging

from redis_enterprise_services.cluster.rejection_kind import is_gone, none_if_not_found
from redis_enterprise_services.consts.cluster_api import STATUS_FIELD
from redis_enterprise_services.consts.databases import DATABASE_BUSY_ERROR_CODE, DATABASE_DELETING_STATUS
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.databases.polling_database_waiter import PollingDatabaseWaiter
from redis_enterprise_services.dtos.cluster.cluster_objects import ClusterObject, DeletionStarted
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError
from redis_enterprise_services.resources.models import DeletedResource, DeleteResourceInput
from redis_enterprise_services.resources.resource_kind import ResourceKind
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.cluster_resources import ClusterResources, ClusterResourcesOpener
from redis_enterprise_services.steps.delete_resource import deleted

logger: logging.Logger = logging.getLogger(name=__name__)


class DeleteDatabaseStep(SagaStep[DeleteResourceInput, DeletedResource]):
    def __init__(
        self,
        *,
        resource_kind: ResourceKind[DatabaseToCreate],
        deletion_waiter: PollingDatabaseWaiter,
        clusters: ClusterResourcesOpener,
    ) -> None:
        self._resource_kind: ResourceKind[DatabaseToCreate] = resource_kind
        self._deletion_waiter: PollingDatabaseWaiter = deletion_waiter
        self._clusters: ClusterResourcesOpener = clusters

    @property
    def kind(self) -> StepKind:
        return StepKind.PIVOT

    def execute(self, *, step_input: DeleteResourceInput, keep_result: KeepResult[DeletedResource]) -> None:
        cluster: ClusterResources = self._clusters.open(address=step_input.cluster)
        repository: RestResourceRepository[DatabaseToCreate] = cluster.of_kind(kind=self._resource_kind)
        deletion: DeletionStarted | None = none_if_not_found(
            call=lambda: start_or_join_deletion(repository=repository, uid=step_input.uid)
        )
        if deletion is None:
            logger.info(msg=f"database {step_input.name} (uid {step_input.uid}) is already gone")
            keep_result(result=deleted(step_input=step_input, already_gone=True))
            return
        keep_result(result=deleted(step_input=step_input, already_gone=False))
        self._deletion_waiter.wait_for_pending_deletion(
            connection=cluster.connection, uid=step_input.uid, action_uid=None
        )

    def find_outcome(
        self,
        *,
        step_input: DeleteResourceInput,
        kept_result: DeletedResource | None,
        keep_result_if_none_kept: KeepResult[DeletedResource],
    ) -> DeletedResource | None:
        cluster: ClusterResources = self._clusters.open(address=step_input.cluster)
        if kept_result is not None:
            self._deletion_waiter.wait_for_pending_deletion(
                connection=cluster.connection, uid=step_input.uid, action_uid=None
            )
            return kept_result
        repository: RestResourceRepository[DatabaseToCreate] = cluster.of_kind(kind=self._resource_kind)
        if not is_gone(call=lambda: repository.read_created(uid=step_input.uid)):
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
    database: ClusterObject = repository.read_created(uid=uid)
    return database.fields.get(STATUS_FIELD) == DATABASE_DELETING_STATUS
