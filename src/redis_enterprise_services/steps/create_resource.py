import logging

from redis_enterprise_services.cluster.rejection_kind import is_not_found
from redis_enterprise_services.dtos.cluster.cluster_objects import (
    CreatedResource,
    DeletionStarted,
    NamedResource,
)
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import (
    ClusterRejectedRequestError,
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
        repositories: ResourceRepositoryOpener[TSpec],
        completion_waiter: ResourceCompletionWaiter,
    ) -> None:
        self._repositories: ResourceRepositoryOpener[TSpec] = repositories
        self._completion_waiter: ResourceCompletionWaiter = completion_waiter

    @property
    def kind(self) -> StepKind:
        return StepKind.COMPENSATABLE

    def execute(
        self, *, step_input: CreateResourceInput[TSpec], keep_result: KeepResult[CreatedResource]
    ) -> None:
        repository: RestResourceRepository[TSpec] = self._repositories.open(address=step_input.cluster)
        created_with_secrets: CreatedResource = repository.start_creation(spec=step_input.spec)
        keep_result(result=repository.without_secrets(created=created_with_secrets))
        raise_if_incomplete(repository=repository, spec=step_input.spec, created=created_with_secrets)
        self._completion_waiter.wait_for_pending_creation(
            cluster=step_input.cluster, resource=created_with_secrets
        )

    def find_outcome(
        self,
        *,
        step_input: CreateResourceInput[TSpec],
        kept_result: CreatedResource | None,
        keep_result_if_none_kept: KeepResult[CreatedResource],
    ) -> CreatedResource | None:
        repository: RestResourceRepository[TSpec] = self._repositories.open(address=step_input.cluster)
        if kept_result:
            return self._outcome_of_kept(
                repository=repository, step_input=step_input, kept_result=kept_result
            )
        return self._outcome_found_by_name(
            repository=repository, step_input=step_input, keep_result=keep_result_if_none_kept
        )

    def compensate(self, *, step_input: CreateResourceInput[TSpec], result: CreatedResource) -> None:
        logger.info(msg=f"removing created {result.name}")
        repository: RestResourceRepository[TSpec] = self._repositories.open(address=step_input.cluster)
        deletion: DeletionStarted | None = start_deletion_unless_gone(repository=repository, resource=result)
        if deletion:
            self._completion_waiter.wait_for_pending_deletion(
                cluster=step_input.cluster, uid=result.uid, action_uid=deletion.action_uid
            )

    def _outcome_of_kept(
        self,
        *,
        repository: RestResourceRepository[TSpec],
        step_input: CreateResourceInput[TSpec],
        kept_result: CreatedResource,
    ) -> CreatedResource | None:
        current_with_secrets: CreatedResource | None = read_unless_gone(
            repository=repository, kept=kept_result
        )
        if not current_with_secrets:
            return None
        raise_if_incomplete(repository=repository, spec=step_input.spec, created=current_with_secrets)
        self._completion_waiter.wait_for_pending_creation(cluster=step_input.cluster, resource=kept_result)
        return kept_result

    def _outcome_found_by_name(
        self,
        *,
        repository: RestResourceRepository[TSpec],
        step_input: CreateResourceInput[TSpec],
        keep_result: KeepResult[CreatedResource],
    ) -> CreatedResource | None:
        current_with_secrets: CreatedResource | None = read_by_name(
            repository=repository, name=step_input.spec.name
        )
        if not current_with_secrets:
            return None
        result_to_keep: CreatedResource = repository.without_secrets(created=current_with_secrets)
        keep_result(result=result_to_keep)
        raise_if_incomplete(repository=repository, spec=step_input.spec, created=current_with_secrets)
        self._completion_waiter.wait_for_pending_creation(cluster=step_input.cluster, resource=result_to_keep)
        return result_to_keep


def read_by_name[TSpec: NamedSpec](
    *, repository: RestResourceRepository[TSpec], name: str
) -> CreatedResource | None:
    found: NamedResource | None = only_one_named(found=repository.find_by_name(name=name), name=name)
    return repository.read(uid=found.uid) if found else None


def read_unless_gone[TSpec: NamedSpec](
    *, repository: RestResourceRepository[TSpec], kept: CreatedResource
) -> CreatedResource | None:
    try:
        return repository.read(uid=kept.uid)
    except ClusterRejectedRequestError as error:
        if not is_not_found(error=error):
            raise
        logger.warning(msg=f"kept {kept.name} (uid {kept.uid}) is no longer on the cluster")
        return None


def start_deletion_unless_gone[TSpec: NamedSpec](
    *, repository: RestResourceRepository[TSpec], resource: CreatedResource
) -> DeletionStarted | None:
    try:
        return repository.start_deletion(uid=resource.uid)
    except ClusterRejectedRequestError as error:
        if not is_not_found(error=error):
            raise
        logger.info(msg=f"{resource.name} is already gone")
        return None


def raise_if_incomplete[TSpec: NamedSpec](
    *, repository: RestResourceRepository[TSpec], spec: TSpec, created: CreatedResource
) -> None:
    missing: list[str] = repository.missing_fields(spec=spec, created=created)
    if missing:
        raise IncompleteClusterObjectError(
            message=f"created {created.name} (uid {created.uid}) came back without a value for {missing}"
        )
