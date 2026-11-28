import logging

from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.cluster.models import ClusterTarget
from redis_enterprise_services.cluster.rejection_kind import is_gone, none_if_not_found
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.resources.models import (
    DeletedResource,
    DeleteResourceInput,
    DeletionStarted,
    NamedSpec,
)
from redis_enterprise_services.resources.resource_completion_waiter import ResourceCompletionWaiter
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)


class DeleteResourceStep[TSpec: NamedSpec](SagaStep[DeleteResourceInput, DeletedResource]):
    def __init__(
        self,
        *,
        repository: RestResourceRepository[TSpec],
        completion_waiter: ResourceCompletionWaiter,
        target_resolver: ClusterTargetResolver,
    ) -> None:
        self._repository: RestResourceRepository[TSpec] = repository
        self._completion_waiter: ResourceCompletionWaiter = completion_waiter
        self._target_resolver: ClusterTargetResolver = target_resolver

    @property
    def kind(self) -> StepKind:
        return StepKind.RETRIABLE

    def execute(self, *, step_input: DeleteResourceInput, keep_result: KeepResult[DeletedResource]) -> None:
        target: ClusterTarget = self._target_resolver.target_for(address=step_input.cluster)
        deletion: DeletionStarted | None = none_if_not_found(
            call=lambda: self._repository.start_deletion(target=target, uid=step_input.uid)
        )
        if deletion is None:
            logger.info(msg=f"{step_input.name} (uid {step_input.uid}) is already gone")
            keep_result(result=deleted(step_input=step_input, already_gone=True))
            return
        self._completion_waiter.wait_for_pending_deletion(
            target=target, uid=step_input.uid, action_uid=deletion.action_uid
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
        target: ClusterTarget = self._target_resolver.target_for(address=step_input.cluster)
        if not is_gone(call=lambda: self._repository.read_created(target=target, uid=step_input.uid)):
            return None
        found: DeletedResource = deleted(step_input=step_input, already_gone=False)
        keep_result_if_none_kept(result=found)
        return found

    def compensate(self, *, step_input: DeleteResourceInput, result: DeletedResource) -> None:
        logger.info(msg=f"a deletion is not undone: {step_input.name} (uid {step_input.uid}) stays deleted")


def deleted(*, step_input: DeleteResourceInput, already_gone: bool) -> DeletedResource:
    return DeletedResource(uid=step_input.uid, name=step_input.name, already_gone=already_gone)
