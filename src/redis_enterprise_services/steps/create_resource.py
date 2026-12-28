import logging
from typing import Any

from redis_enterprise_services.cluster.rejection_kind import none_if_not_found
from redis_enterprise_services.dtos.cluster.cluster_objects import (
    ActionStarted,
    CreatedResource,
    NamedResource,
)
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import (
    IncompleteClusterObjectError,
)
from redis_enterprise_services.resources.models import CreateResourceInput, NamedSpec
from redis_enterprise_services.resources.resource_completion_waiter import ResourceCompletionWaiter
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener
from redis_enterprise_services.resources.rest_resource_repository import (
    RestResourceRepository,
    only_one_named,
)
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)


class CreateResourceStep[TSpec: NamedSpec](SagaStep[CreateResourceInput[TSpec], CreatedResource]):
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
        return StepKind.COMPENSATABLE

    @property
    def name(self) -> str:
        return f"{super().name}/{self._repositories.resource_kind}"

    def execute(
        self, *, step_input: CreateResourceInput[TSpec], keep_result: KeepResult[CreatedResource]
    ) -> None:
        repository: RestResourceRepository[TSpec, Any] = self._repositories.open(address=step_input.cluster)
        created: CreatedResource = repository.start_creation(spec=step_input.spec)
        keep_result(result=created)
        self._wait_until_complete(repository=repository, step_input=step_input, created=created)

    def find_outcome(
        self,
        *,
        step_input: CreateResourceInput[TSpec],
        kept_result: CreatedResource | None,
        keep_result_if_none_kept: KeepResult[CreatedResource],
    ) -> CreatedResource | None:
        repository: RestResourceRepository[TSpec, Any] = self._repositories.open(address=step_input.cluster)
        if kept_result:
            return self._outcome_of_kept(
                repository=repository, step_input=step_input, kept_result=kept_result
            )
        return self._outcome_found_by_name(
            repository=repository, step_input=step_input, keep_result=keep_result_if_none_kept
        )

    def compensate(self, *, step_input: CreateResourceInput[TSpec], result: CreatedResource) -> None:
        logger.info(msg=f"removing created {result.name}")
        repository: RestResourceRepository[TSpec, Any] = self._repositories.open(address=step_input.cluster)
        deletion: ActionStarted | None = start_deletion_unless_gone(repository=repository, resource=result)
        if deletion:
            self._completion_waiter.wait_for_pending_deletion(
                cluster=step_input.cluster, uid=result.uid, action_uid=deletion.action_uid
            )

    def _outcome_of_kept(
        self,
        *,
        repository: RestResourceRepository[TSpec, Any],
        step_input: CreateResourceInput[TSpec],
        kept_result: CreatedResource,
    ) -> CreatedResource | None:
        current: CreatedResource | None = read_unless_gone(repository=repository, kept=kept_result)
        if not current:
            return None
        raise_if_incomplete(repository=repository, spec=step_input.spec, created=current)
        self._completion_waiter.wait_for_pending_creation(cluster=step_input.cluster, resource=kept_result)
        return kept_result

    def _outcome_found_by_name(
        self,
        *,
        repository: RestResourceRepository[TSpec, Any],
        step_input: CreateResourceInput[TSpec],
        keep_result: KeepResult[CreatedResource],
    ) -> CreatedResource | None:
        current: CreatedResource | None = read_by_name(repository=repository, name=step_input.spec.name)
        if not current:
            return None
        keep_result(result=current)
        self._wait_until_complete(repository=repository, step_input=step_input, created=current)
        return current

    def _wait_until_complete(
        self,
        *,
        repository: RestResourceRepository[TSpec, Any],
        step_input: CreateResourceInput[TSpec],
        created: CreatedResource,
    ) -> None:
        raise_if_incomplete(repository=repository, spec=step_input.spec, created=created)
        self._completion_waiter.wait_for_pending_creation(cluster=step_input.cluster, resource=created)


def read_by_name[TSpec: NamedSpec](
    *, repository: RestResourceRepository[TSpec, Any], name: str
) -> CreatedResource | None:
    found: NamedResource | None = only_one_named(found=repository.find_by_name(name=name), name=name)
    return repository.read(uid=found.uid) if found else None


def read_unless_gone[TSpec: NamedSpec](
    *, repository: RestResourceRepository[TSpec, Any], kept: CreatedResource
) -> CreatedResource | None:
    current: CreatedResource | None = none_if_not_found(call=lambda: repository.read(uid=kept.uid))
    if not current:
        logger.warning(msg=f"kept {kept.name} (uid {kept.uid}) is no longer on the cluster")
    return current


def start_deletion_unless_gone[TSpec: NamedSpec](
    *, repository: RestResourceRepository[TSpec, Any], resource: CreatedResource
) -> ActionStarted | None:
    deletion: ActionStarted | None = none_if_not_found(
        call=lambda: repository.start_deletion(uid=resource.uid)
    )
    if not deletion:
        logger.info(msg=f"{resource.name} is already gone")
    return deletion


def raise_if_incomplete[TSpec: NamedSpec](
    *, repository: RestResourceRepository[TSpec, Any], spec: TSpec, created: CreatedResource
) -> None:
    missing: list[str] = repository.missing_fields(spec=spec, created=created)
    if missing:
        raise IncompleteClusterObjectError(
            message=f"created {created.name} (uid {created.uid}) came back without a value for {missing}"
        )
