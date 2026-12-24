import logging
from typing import Any

from redis_enterprise_services.cluster.rejection_kind import is_gone, none_if_not_found
from redis_enterprise_services.dtos.cluster.cluster_objects import ActionStarted
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.resources.deleted_resource import deleted_resource
from redis_enterprise_services.resources.models import DeletedResource, DeleteResourceInput, NamedSpec
from redis_enterprise_services.resources.resource_completion_waiter import ResourceCompletionWaiter
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)


class DeleteResourceStep[TSpec: NamedSpec](SagaStep[DeleteResourceInput, DeletedResource]):
    def __init__(
        self,
        *,
        repositories: ResourceRepositoryOpener[TSpec, Any],
        completion_waiter: ResourceCompletionWaiter,
    ) -> None:
        self._repositories: ResourceRepositoryOpener[TSpec, Any] = repositories
        self._completion_waiter: ResourceCompletionWaiter = completion_waiter

    @property
    def kind(self) -> StepKind:
        return StepKind.RETRIABLE

    @property
    def name(self) -> str:
        return f"{super().name}/{self._repositories.resource_kind}"

    def execute(self, *, step_input: DeleteResourceInput, keep_result: KeepResult[DeletedResource]) -> None:
        repository: RestResourceRepository[TSpec, Any] = self._repositories.open(address=step_input.cluster)
        deletion: ActionStarted | None = none_if_not_found(
            call=lambda: repository.start_deletion(uid=step_input.uid)
        )
        if not deletion:
            logger.info(msg=f"{step_input.name} (uid {step_input.uid}) is already gone")
            keep_result(result=deleted_resource(step_input=step_input, already_gone=True))
            return
        self._completion_waiter.wait_for_pending_deletion(
            cluster=step_input.cluster, uid=step_input.uid, action_uid=deletion.action_uid
        )
        keep_result(result=deleted_resource(step_input=step_input, already_gone=False))

    def find_outcome(
        self,
        *,
        step_input: DeleteResourceInput,
        kept_result: DeletedResource | None,
        keep_result_if_none_kept: KeepResult[DeletedResource],
    ) -> DeletedResource | None:
        if kept_result:
            return kept_result
        repository: RestResourceRepository[TSpec, Any] = self._repositories.open(address=step_input.cluster)
        if not is_gone(call=lambda: repository.read(uid=step_input.uid)):
            return None
        found: DeletedResource = deleted_resource(step_input=step_input, already_gone=False)
        keep_result_if_none_kept(result=found)
        return found

    def compensate(self, *, step_input: DeleteResourceInput, result: DeletedResource) -> None:
        logger.info(msg=f"a deletion is not undone: {step_input.name} (uid {step_input.uid}) stays deleted")
