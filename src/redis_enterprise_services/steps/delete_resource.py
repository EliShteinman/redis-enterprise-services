import logging

from redis_enterprise_services.cluster.rejection_kind import is_gone, none_if_not_found
from redis_enterprise_services.dtos.cluster.cluster_objects import DeletionStarted
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.resources.models import DeletedResource, DeleteResourceInput, NamedSpec
from redis_enterprise_services.resources.resource_completion_waiter import ResourceCompletionWaiter
from redis_enterprise_services.resources.resource_kind import ResourceKind
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.cluster_resources import ClusterResources, ClusterResourcesOpener

logger: logging.Logger = logging.getLogger(name=__name__)


class DeleteResourceStep[TSpec: NamedSpec](SagaStep[DeleteResourceInput, DeletedResource]):
    def __init__(
        self,
        *,
        resource_kind: ResourceKind[TSpec],
        completion_waiter: ResourceCompletionWaiter,
        clusters: ClusterResourcesOpener,
    ) -> None:
        self._resource_kind: ResourceKind[TSpec] = resource_kind
        self._completion_waiter: ResourceCompletionWaiter = completion_waiter
        self._clusters: ClusterResourcesOpener = clusters

    @property
    def kind(self) -> StepKind:
        return StepKind.RETRIABLE

    def execute(self, *, step_input: DeleteResourceInput, keep_result: KeepResult[DeletedResource]) -> None:
        cluster: ClusterResources = self._clusters.open(address=step_input.cluster)
        repository: RestResourceRepository[TSpec] = cluster.of_kind(kind=self._resource_kind)
        deletion: DeletionStarted | None = none_if_not_found(
            call=lambda: repository.start_deletion(uid=step_input.uid)
        )
        if deletion is None:
            logger.info(msg=f"{step_input.name} (uid {step_input.uid}) is already gone")
            keep_result(result=deleted(step_input=step_input, already_gone=True))
            return
        self._completion_waiter.wait_for_pending_deletion(
            connection=cluster.connection, uid=step_input.uid, action_uid=deletion.action_uid
        )
        keep_result(result=deleted(step_input=step_input, already_gone=False))

    def find_outcome(
        self,
        *,
        step_input: DeleteResourceInput,
        kept_result: DeletedResource | None,
        keep_result_if_none_kept: KeepResult[DeletedResource],
    ) -> DeletedResource | None:
        if kept_result is not None:
            return kept_result
        repository: RestResourceRepository[TSpec] = self._clusters.open(address=step_input.cluster).of_kind(
            kind=self._resource_kind
        )
        if not is_gone(call=lambda: repository.read_created(uid=step_input.uid)):
            return None
        found: DeletedResource = deleted(step_input=step_input, already_gone=False)
        keep_result_if_none_kept(result=found)
        return found

    def compensate(self, *, step_input: DeleteResourceInput, result: DeletedResource) -> None:
        logger.info(msg=f"a deletion is not undone: {step_input.name} (uid {step_input.uid}) stays deleted")


def deleted(*, step_input: DeleteResourceInput, already_gone: bool) -> DeletedResource:
    return DeletedResource(uid=step_input.uid, name=step_input.name, already_gone=already_gone)
