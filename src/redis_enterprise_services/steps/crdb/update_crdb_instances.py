import logging
from typing import ClassVar, Self

from pydantic import BaseModel, ConfigDict, model_validator

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_instance_values import (
    held_instance_values,
    instance_values,
)
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.crdbs.crdb_tasks import CrdbTasks, undo_task_id
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.steps.crdb_instances_snapshot import CrdbInstancesSnapshot, InstanceValues
from redis_enterprise_services.enums.database import HeldValues
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import UpdateOutcomeUnclearError
from redis_enterprise_services.models.non_empty import NonEmptyMap
from redis_enterprise_services.saga.contract.saga_step import KeepResult
from redis_enterprise_services.steps.returned_outcome_step import ReturnedOutcomeStep

logger: logging.Logger = logging.getLogger(name=__name__)


class UpdateCrdbInstancesInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    coordinator: ClusterAddress
    guid: str
    values_by_instance: NonEmptyMap[int, DatabaseFields]
    task_id: str

    @model_validator(mode="after")
    def reject_an_instance_without_values(self) -> Self:
        empty: list[int] = [
            instance_id
            for instance_id, values in self.values_by_instance.items()
            if not values.filled_field_names()
        ]
        if empty:
            raise ValueError(f"instances {empty} have no values to change")
        return self


class UpdateCrdbInstancesStep(ReturnedOutcomeStep[UpdateCrdbInstancesInput, CrdbInstancesSnapshot]):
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
            coordinator=step_input.coordinator,
            guid=step_input.guid,
            values_by_instance=step_input.values_by_instance,
            task_id=step_input.task_id,
        )

    def look_up_outcome(
        self,
        *,
        step_input: UpdateCrdbInstancesInput,
        kept_result: CrdbInstancesSnapshot | None,
    ) -> CrdbInstancesSnapshot | None:
        if not kept_result:
            return None
        self._crdb_tasks.finish_if_sent(cluster=step_input.coordinator, task_id=step_input.task_id)
        crdb_holds: HeldValues = self._held(step_input=step_input, old=kept_result)
        match crdb_holds:
            case HeldValues.NEW | HeldValues.BOTH:
                return kept_result
            case HeldValues.OLD:
                return None
            case HeldValues.NEITHER:
                raise holds_neither_error(guid=step_input.guid)

    def compensate(self, *, step_input: UpdateCrdbInstancesInput, result: CrdbInstancesSnapshot) -> None:
        logger.info(msg=f"restoring the instance values of CRDB {step_input.guid}")
        undo_id: str = undo_task_id(task_id=step_input.task_id)
        self._wait_for_running_update_and_undo(
            coordinator=step_input.coordinator, task_id=step_input.task_id, undo_id=undo_id
        )
        crdb_holds: HeldValues = self._held(step_input=step_input, old=result)
        match crdb_holds:
            case HeldValues.OLD | HeldValues.BOTH:
                logger.info(msg=f"CRDB {step_input.guid} already has its old instance values")
            case HeldValues.NEW:
                self._apply(
                    coordinator=step_input.coordinator,
                    guid=step_input.guid,
                    values_by_instance=result.values_by_instance,
                    task_id=undo_id,
                )
            case HeldValues.NEITHER:
                raise changed_after_update_error(guid=step_input.guid)

    def _wait_for_running_update_and_undo(
        self, *, coordinator: ClusterAddress, task_id: str, undo_id: str
    ) -> None:
        for sent_task_id in (task_id, undo_id):
            self._crdb_tasks.wait_if_running(cluster=coordinator, task_id=sent_task_id)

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
                instance_id: instance_values(
                    crdb=crdb, instance_id=instance_id, names=values.filled_field_names()
                )
                for instance_id, values in step_input.values_by_instance.items()
            }
        )

    def _apply(
        self, *, coordinator: ClusterAddress, guid: str, values_by_instance: InstanceValues, task_id: str
    ) -> None:
        repository: RestCrdbRepository = self._crdbs.open(address=coordinator)
        self._crdb_tasks.send_and_wait(
            send=lambda: repository.start_instances_update(
                guid=guid, values_by_instance=values_by_instance, task_id=task_id
            ),
            cluster=coordinator,
            task_id=task_id,
        )


def holds_neither_error(*, guid: str) -> UpdateOutcomeUnclearError:
    return UpdateOutcomeUnclearError(message=f"CRDB {guid} holds neither the old nor the new instance values")


def changed_after_update_error(*, guid: str) -> UpdateOutcomeUnclearError:
    return UpdateOutcomeUnclearError(
        message=f"CRDB {guid} changed after the update, not restored over that change"
    )
