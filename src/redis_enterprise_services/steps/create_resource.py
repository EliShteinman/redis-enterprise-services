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
        created: CreatedResource = repository.start_creation(spec=step_input.spec)
        self._keep_and_wait_until_complete(
            repository=repository,
            step_input=step_input,
            created=created,
            result=repository.without_secrets(created=created),
            keep_result=keep_result,
        )

    def find_outcome(
        self,
        *,
        step_input: CreateResourceInput[TSpec],
        kept_result: CreatedResource | None,
        keep_result_if_none_kept: KeepResult[CreatedResource],
    ) -> CreatedResource | None:
        repository: RestResourceRepository[TSpec] = self._repositories.open(address=step_input.cluster)
        current: CreatedResource | None = read_current(
            repository=repository, name=step_input.spec.name, kept_result=kept_result
        )
        if not current:
            return None
        result: CreatedResource = kept_result if kept_result else repository.without_secrets(created=current)
        self._keep_and_wait_until_complete(
            repository=repository,
            step_input=step_input,
            created=current,
            result=result,
            keep_result=keep_result_if_none_kept,
        )
        return result

    def compensate(self, *, step_input: CreateResourceInput[TSpec], result: CreatedResource) -> None:
        logger.info(msg=f"removing created {result.name}")
        repository: RestResourceRepository[TSpec] = self._repositories.open(address=step_input.cluster)
        deletion: DeletionStarted | None = start_deletion_unless_gone(repository=repository, resource=result)
        if deletion:
            self._completion_waiter.wait_for_pending_deletion(
                cluster=step_input.cluster, uid=result.uid, action_uid=deletion.action_uid
            )

    def _keep_and_wait_until_complete(
        self,
        *,
        repository: RestResourceRepository[TSpec],
        step_input: CreateResourceInput[TSpec],
        created: CreatedResource,
        result: CreatedResource,
        keep_result: KeepResult[CreatedResource],
    ) -> None:
        missing: list[str] = repository.missing_fields(spec=step_input.spec, created=created)
        keep_result(result=result)
        raise_if_incomplete(created=created, missing=missing)
        self._completion_waiter.wait_for_pending_creation(cluster=step_input.cluster, resource=result)


def read_current[TSpec: NamedSpec](
    *, repository: RestResourceRepository[TSpec], name: str, kept_result: CreatedResource | None
) -> CreatedResource | None:
    if kept_result:
        return read_unless_gone(repository=repository, kept_result=kept_result)
    found: NamedResource | None = only_one_named(found=repository.find_by_name(name=name), name=name)
    return repository.read(uid=found.uid) if found else None


def read_unless_gone[TSpec: NamedSpec](
    *, repository: RestResourceRepository[TSpec], kept_result: CreatedResource
) -> CreatedResource | None:
    try:
        return repository.read(uid=kept_result.uid)
    except ClusterRejectedRequestError as error:
        if not is_not_found(error=error):
            raise
        logger.warning(msg=f"kept {kept_result.name} (uid {kept_result.uid}) is no longer on the cluster")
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


def raise_if_incomplete(*, created: CreatedResource, missing: list[str]) -> None:
    if missing:
        raise IncompleteClusterObjectError(
            message=f"created {created.name} (uid {created.uid}) came back without a value for {missing}"
        )
