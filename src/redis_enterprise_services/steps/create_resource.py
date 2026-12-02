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
from redis_enterprise_services.resources.resource_kind import ResourceKind
from redis_enterprise_services.resources.rest_resource_repository import (
    RestResourceRepository,
    only_one_named,
)
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.cluster_resources import ClusterResources, ClusterResourcesOpener

logger: logging.Logger = logging.getLogger(name=__name__)


class CreateResourceStep[TSpec: NamedSpec](SagaStep[CreateResourceInput[TSpec], CreatedResource]):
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
        return StepKind.COMPENSATABLE

    def execute(
        self, *, step_input: CreateResourceInput[TSpec], keep_result: KeepResult[CreatedResource]
    ) -> None:
        cluster: ClusterResources = self._clusters.open(address=step_input.cluster)
        repository: RestResourceRepository[TSpec] = cluster.of_kind(kind=self._resource_kind)
        created: CreatedResource = repository.start_creation(spec=step_input.spec)
        missing: list[str] = repository.missing_fields(spec=step_input.spec, created=created)
        keep_result(result=repository.without_secrets(created=created))
        raise_if_incomplete(created=created, missing=missing)
        self._completion_waiter.wait_for_pending_creation(connection=cluster.connection, resource=created)

    def find_outcome(
        self,
        *,
        step_input: CreateResourceInput[TSpec],
        kept_result: CreatedResource | None,
        keep_result_if_none_kept: KeepResult[CreatedResource],
    ) -> CreatedResource | None:
        cluster: ClusterResources = self._clusters.open(address=step_input.cluster)
        repository: RestResourceRepository[TSpec] = cluster.of_kind(kind=self._resource_kind)
        current: CreatedResource | None = read_current(
            repository=repository, name=step_input.spec.name, kept_result=kept_result
        )
        if current is None:
            return None
        missing: list[str] = repository.missing_fields(spec=step_input.spec, created=current)
        kept: CreatedResource = kept_result or repository.without_secrets(created=current)
        keep_result_if_none_kept(result=kept)
        raise_if_incomplete(created=current, missing=missing)
        self._completion_waiter.wait_for_pending_creation(connection=cluster.connection, resource=kept)
        return kept

    def compensate(self, *, step_input: CreateResourceInput[TSpec], result: CreatedResource) -> None:
        logger.info(msg=f"removing created {result.name}")
        cluster: ClusterResources = self._clusters.open(address=step_input.cluster)
        try:
            deletion: DeletionStarted = cluster.of_kind(kind=self._resource_kind).start_deletion(
                uid=result.uid
            )
        except ClusterRejectedRequestError as error:
            if not is_not_found(error=error):
                raise
            logger.info(msg=f"{result.name} is already gone")
            return
        self._completion_waiter.wait_for_pending_deletion(
            connection=cluster.connection, uid=result.uid, action_uid=deletion.action_uid
        )


def read_current[TSpec: NamedSpec](
    *, repository: RestResourceRepository[TSpec], name: str, kept_result: CreatedResource | None
) -> CreatedResource | None:
    if kept_result is not None:
        return kept_or_none(repository=repository, kept_result=kept_result)
    found: NamedResource | None = only_one_named(found=repository.find_by_name(name=name), name=name)
    if found is None:
        return None
    return repository.read_created(uid=found.uid)


def kept_or_none[TSpec: NamedSpec](
    *, repository: RestResourceRepository[TSpec], kept_result: CreatedResource
) -> CreatedResource | None:
    try:
        return repository.read_created(uid=kept_result.uid)
    except ClusterRejectedRequestError as error:
        if not is_not_found(error=error):
            raise
        logger.warning(msg=f"kept {kept_result.name} (uid {kept_result.uid}) is no longer on the cluster")
        return None


def raise_if_incomplete(*, created: CreatedResource, missing: list[str]) -> None:
    if missing:
        raise IncompleteClusterObjectError(
            message=f"created {created.name} (uid {created.uid}) came back without a value for {missing}"
        )
