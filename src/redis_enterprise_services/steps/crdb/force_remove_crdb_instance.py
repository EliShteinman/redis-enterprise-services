import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.crdbs.crdb_tasks import CrdbTasks
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.dtos.steps.removed_instance import RemovedInstance
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import CrdbTaskFailedError
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)


class ForceRemoveCrdbInstanceInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    coordinator: ClusterAddress
    guid: str
    instance_id: int
    task_id: str


class ForceRemoveCrdbInstanceStep(SagaStep[ForceRemoveCrdbInstanceInput, RemovedInstance]):
    def __init__(self, *, crdbs: CrdbRepositoryOpener, crdb_tasks: CrdbTasks) -> None:
        self._crdbs: CrdbRepositoryOpener = crdbs
        self._crdb_tasks: CrdbTasks = crdb_tasks

    @property
    def kind(self) -> StepKind:
        return StepKind.PIVOT

    def execute(
        self, *, step_input: ForceRemoveCrdbInstanceInput, keep_result: KeepResult[RemovedInstance]
    ) -> None:
        if not self._is_member(step_input=step_input):
            logger.info(msg=f"instance {step_input.instance_id} already left CRDB {step_input.guid}")
            keep_result(result=RemovedInstance(instance_id=step_input.instance_id, already_gone=True))
            return
        try:
            self._remove(step_input=step_input)
        except CrdbTaskFailedError:
            if self._is_member(step_input=step_input):
                raise
        keep_result(result=RemovedInstance(instance_id=step_input.instance_id, already_gone=False))

    def find_outcome(
        self,
        *,
        step_input: ForceRemoveCrdbInstanceInput,
        kept_result: RemovedInstance | None,
        keep_result_if_none_kept: KeepResult[RemovedInstance],
    ) -> RemovedInstance | None:
        if kept_result:
            return kept_result
        was_sent: bool = self._was_sent(step_input=step_input)
        if self._is_member(step_input=step_input):
            return None
        result: RemovedInstance = RemovedInstance(
            instance_id=step_input.instance_id, already_gone=not was_sent
        )
        keep_result_if_none_kept(result=result)
        return result

    def compensate(self, *, step_input: ForceRemoveCrdbInstanceInput, result: RemovedInstance) -> None:
        logger.info(
            msg=f"a forced removal is not undone: instance {result.instance_id} stays out of CRDB "
            f"{step_input.guid}"
        )

    def _remove(self, *, step_input: ForceRemoveCrdbInstanceInput) -> None:
        coordinator: RestCrdbRepository = self._crdbs.open(address=step_input.coordinator)
        self._crdb_tasks.send_and_wait(
            send=lambda: coordinator.start_forced_instance_removal(
                guid=step_input.guid, instance_id=step_input.instance_id, task_id=step_input.task_id
            ),
            cluster=step_input.coordinator,
            task_id=step_input.task_id,
        )

    def _was_sent(self, *, step_input: ForceRemoveCrdbInstanceInput) -> bool:
        try:
            return bool(
                self._crdb_tasks.finish_if_sent(cluster=step_input.coordinator, task_id=step_input.task_id)
            )
        except CrdbTaskFailedError:
            if self._is_member(step_input=step_input):
                raise
            return True

    def _is_member(self, *, step_input: ForceRemoveCrdbInstanceInput) -> bool:
        crdb: Crdb = self._crdbs.open(address=step_input.coordinator).read(guid=step_input.guid)
        return crdb.has_instance(instance_id=step_input.instance_id)
