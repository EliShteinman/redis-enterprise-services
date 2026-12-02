import logging
from typing import ClassVar, Self

from pydantic import BaseModel, ConfigDict, JsonValue, model_validator

from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.waiting.crdb_tasks import CrdbTasks, undo_task_id
from redis_enterprise_services.consts.databases import (
    DATABASE_FIELDS_DEFAULTING_TO_EMPTY_LIST,
    ORDER_INSENSITIVE_DATABASE_FIELDS,
)
from redis_enterprise_services.crdbs.crdb_repositories import CrdbRepositories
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
from redis_enterprise_services.steps.cluster_resources import ClusterResourcesOpener
from redis_enterprise_services.steps.held_values import held_values

logger: logging.Logger = logging.getLogger(name=__name__)

type InstanceValues = dict[int, dict[str, JsonValue]]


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
    def __init__(
        self,
        *,
        crdbs: CrdbRepositories,
        crdb_tasks: CrdbTasks,
        clusters: ClusterResourcesOpener,
    ) -> None:
        self._crdbs: CrdbRepositories = crdbs
        self._crdb_tasks: CrdbTasks = crdb_tasks
        self._clusters: ClusterResourcesOpener = clusters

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
            self._crdb_tasks.settle(connection=self._coordinator(step_input=step_input), task_id=task_id)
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
        coordinator: ClusterConnection = self._coordinator(step_input=step_input)
        task: JsonValue | None = self._crdb_tasks.task_or_none(
            connection=coordinator, task_id=step_input.task_id
        )
        if task is not None:
            self._crdb_tasks.finished_task(connection=coordinator, task=task, task_id=step_input.task_id)

    def _held(self, *, step_input: UpdateCrdbInstancesInput, old: CrdbInstancesSnapshot) -> HeldValues:
        current: CrdbInstancesSnapshot = self._current(step_input=step_input)
        return held_values(
            current=flattened(values_by_instance=current.values_by_instance),
            new_values=flattened(values_by_instance=step_input.values_by_instance),
            old_values=flattened(values_by_instance=old.values_by_instance),
            order_insensitive_fields=frozenset(
                instance_field(instance_id=instance_id, name=name)
                for instance_id, values in step_input.values_by_instance.items()
                for name in values
                if name in ORDER_INSENSITIVE_DATABASE_FIELDS
            ),
        )

    def _current(self, *, step_input: UpdateCrdbInstancesInput) -> CrdbInstancesSnapshot:
        crdb: Crdb = self._crdbs.on(connection=self._coordinator(step_input=step_input)).read(
            guid=step_input.guid
        )
        return CrdbInstancesSnapshot(
            values_by_instance={
                instance_id: instance_values(crdb=crdb, instance_id=instance_id, names=list(values))
                for instance_id, values in step_input.values_by_instance.items()
            }
        )

    def _apply(
        self, *, step_input: UpdateCrdbInstancesInput, values_by_instance: InstanceValues, task_id: str
    ) -> None:
        coordinator: ClusterConnection = self._coordinator(step_input=step_input)
        self._crdb_tasks.send_or_join(
            send=lambda: self._crdbs.on(connection=coordinator).start_instances_update(
                guid=step_input.guid,
                values_by_instance=values_by_instance,
                task_id=task_id,
            ),
            task_id=task_id,
        )
        self._crdb_tasks.wait_after_send(connection=coordinator, task_id=task_id)

    def _coordinator(self, *, step_input: UpdateCrdbInstancesInput) -> ClusterConnection:
        return self._clusters.open(address=step_input.coordinator).connection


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


def instance_field(*, instance_id: int, name: str) -> str:
    return f"{instance_id}.{name}"


def flattened(*, values_by_instance: InstanceValues) -> dict[str, JsonValue]:
    return {
        instance_field(instance_id=instance_id, name=name): value
        for instance_id, values in values_by_instance.items()
        for name, value in values.items()
    }
