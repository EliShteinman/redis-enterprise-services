import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.cluster.models import ClusterAddress, ClusterTarget
from redis_enterprise_services.crdbs.crdb_deletion import CrdbDeletion
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)


class DeleteCrdbInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    coordinator: ClusterAddress
    guid: str
    name: str
    task_id: str


class DeletedCrdb(BaseModel):
    guid: str
    name: str
    already_gone: bool


class DeleteCrdbStep(SagaStep[DeleteCrdbInput, DeletedCrdb]):
    def __init__(self, *, crdb_deletion: CrdbDeletion, target_resolver: ClusterTargetResolver) -> None:
        self._crdb_deletion: CrdbDeletion = crdb_deletion
        self._target_resolver: ClusterTargetResolver = target_resolver

    @property
    def kind(self) -> StepKind:
        return StepKind.PIVOT

    def execute(self, *, step_input: DeleteCrdbInput, keep_result: KeepResult[DeletedCrdb]) -> None:
        already_gone: bool = self._crdb_deletion.delete(
            coordinator=self._coordinator(step_input=step_input),
            guid=step_input.guid,
            task_id=step_input.task_id,
        )
        keep_result(result=deleted_crdb(step_input=step_input, already_gone=already_gone))

    def find_outcome(
        self,
        *,
        step_input: DeleteCrdbInput,
        kept_result: DeletedCrdb | None,
        keep_result_if_none_kept: KeepResult[DeletedCrdb],
    ) -> DeletedCrdb | None:
        if kept_result is not None:
            return kept_result
        if not self._crdb_deletion.is_gone(
            coordinator=self._coordinator(step_input=step_input), guid=step_input.guid
        ):
            return None
        found: DeletedCrdb = deleted_crdb(step_input=step_input, already_gone=False)
        keep_result_if_none_kept(result=found)
        return found

    def compensate(self, *, step_input: DeleteCrdbInput, result: DeletedCrdb) -> None:
        logger.info(msg=f"a deletion is not undone: CRDB {step_input.name} stays deleted")

    def _coordinator(self, *, step_input: DeleteCrdbInput) -> ClusterTarget:
        return self._target_resolver.target_for(address=step_input.coordinator)


def deleted_crdb(*, step_input: DeleteCrdbInput, already_gone: bool) -> DeletedCrdb:
    return DeletedCrdb(guid=step_input.guid, name=step_input.name, already_gone=already_gone)
