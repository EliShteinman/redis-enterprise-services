import logging
from typing import ClassVar, Self

from pydantic import BaseModel, ConfigDict, JsonValue, model_validator

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.waiting.crdb_tasks import CrdbTasks, undo_task_id
from redis_enterprise_services.consts.databases import DATABASE_FIELDS_DEFAULTING_TO_EMPTY_LIST
from redis_enterprise_services.crdbs.crdb_instance_values import InstanceValues, held_instance_values
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb, CrdbInstance
from redis_enterprise_services.enums.database import HeldValues
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import (
    IncompleteClusterObjectError,
    UnrestorableFieldsError,
    UpdateOutcomeUnclearError,
)
from redis_enterprise_services.models.non_empty import NonEmptyMap
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)


class UpdateCrdbInstancesInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    coordinator: ClusterAddress
    guid: str
    values_by_instance: NonEmptyMap[int, dict[str, JsonValue]]
    task_id: str

    @model_validator(mode="after")
    def reject_an_instance_without_values(self) -> Self:
        empty: list[int] = [
            instance_id for instance_id, values in self.values_by_instance.items() if not values
        ]
        if empty:
            raise ValueError(f"instances {empty} have no values to change")
        return self


class CrdbInstancesSnapshot(BaseModel):
    values_by_instance: InstanceValues


class UpdateCrdbInstancesStep(SagaStep[UpdateCrdbInstancesInput, CrdbInstancesSnapshot]):
    def __init__(self, *, crdbs: CrdbRepositoryOpener, crdb_tasks: CrdbTasks) -> None:
        self._crdbs: CrdbRepositoryOpener = crdbs
        self._crdb_tasks: CrdbTasks = crdb_tasks

    @property
    def kind(self) -> StepKind:
        return StepKind.COMPENSATABLE

    def execute(
        self, *, step_input: UpdateCrdbInstancesInput, keep_result: KeepResult[CrdbInstancesSnapshot]
    ) -> None:
        keep_result(result=self._current(step_input=step_input))
        self._apply(
            step_input=step_input,
            values_by_instance=step_input.values_by_instance,
            task_id=step_input.task_id,
        )

    def find_outcome(
        self,
        *,
        step_input: UpdateCrdbInstancesInput,
        kept_result: CrdbInstancesSnapshot | None,
        keep_result_if_none_kept: KeepResult[CrdbInstancesSnapshot],
    ) -> CrdbInstancesSnapshot | None:
        if kept_result is None:
            return None
        self._wait_for_its_task(step_input=step_input)
        match self._held(step_input=step_input, old=kept_result):
            case HeldValues.NEW | HeldValues.BOTH:
                return kept_result
            case HeldValues.OLD:
                return None
            case HeldValues.NEITHER:
                raise UpdateOutcomeUnclearError(
                    message=f"CRDB {step_input.guid} holds neither the old nor the new instance values"
                )

    def compensate(self, *, step_input: UpdateCrdbInstancesInput, result: CrdbInstancesSnapshot) -> None:
        logger.info(msg=f"restoring the instance values of CRDB {step_input.guid}")
        undo_id: str = undo_task_id(task_id=step_input.task_id)
        for task_id in (step_input.task_id, undo_id):
            self._crdb_tasks.settle(cluster=step_input.coordinator, task_id=task_id)
        match self._held(step_input=step_input, old=result):
            case HeldValues.OLD | HeldValues.BOTH:
                logger.info(msg=f"CRDB {step_input.guid} already has its old instance values")
            case HeldValues.NEW:
                self._apply(
                    step_input=step_input,
                    values_by_instance=result.values_by_instance,
                    task_id=undo_id,
                )
            case HeldValues.NEITHER:
                raise UpdateOutcomeUnclearError(
                    message=f"CRDB {step_input.guid} changed after the update, not restored over that change"
                )

    def _wait_for_its_task(self, *, step_input: UpdateCrdbInstancesInput) -> None:
        task: JsonValue | None = self._crdb_tasks.task_or_none(
            cluster=step_input.coordinator, task_id=step_input.task_id
        )
        if task is not None:
            self._crdb_tasks.finished_task(
                cluster=step_input.coordinator, task=task, task_id=step_input.task_id
            )

    def _held(self, *, step_input: UpdateCrdbInstancesInput, old: CrdbInstancesSnapshot) -> HeldValues:
        current: CrdbInstancesSnapshot = self._current(step_input=step_input)
        return held_instance_values(
            current=current.values_by_instance,
            new_values=step_input.values_by_instance,
            old_values=old.values_by_instance,
        )

    def _current(self, *, step_input: UpdateCrdbInstancesInput) -> CrdbInstancesSnapshot:
        crdb: Crdb = self._crdbs.open(address=step_input.coordinator).read(guid=step_input.guid)
        return CrdbInstancesSnapshot(
            values_by_instance={
                instance_id: instance_values(crdb=crdb, instance_id=instance_id, names=list(values))
                for instance_id, values in step_input.values_by_instance.items()
            }
        )

    def _apply(
        self, *, step_input: UpdateCrdbInstancesInput, values_by_instance: InstanceValues, task_id: str
    ) -> None:
        coordinator: RestCrdbRepository = self._crdbs.open(address=step_input.coordinator)
        self._crdb_tasks.send_or_join(
            send=lambda: coordinator.start_instances_update(
                guid=step_input.guid,
                values_by_instance=values_by_instance,
                task_id=task_id,
            ),
            task_id=task_id,
        )
        self._crdb_tasks.wait_after_send(cluster=step_input.coordinator, task_id=task_id)


def instance_values(*, crdb: Crdb, instance_id: int, names: list[str]) -> dict[str, JsonValue]:
    instance: CrdbInstance | None = next((i for i in crdb.instances if i.id == instance_id), None)
    if instance is None:
        raise IncompleteClusterObjectError(message=f"CRDB {crdb.guid} has no instance {instance_id}")
    unrestorable: list[str] = [
        name
        for name in names
        if name not in instance.db_config and name not in DATABASE_FIELDS_DEFAULTING_TO_EMPTY_LIST
    ]
    if unrestorable:
        raise UnrestorableFieldsError(
            message=f"CRDB {crdb.guid} instance {instance_id} has no {unrestorable}, so an undo could "
            "not put them back"
        )
    return {name: instance.db_config.get(name, []) for name in names}
