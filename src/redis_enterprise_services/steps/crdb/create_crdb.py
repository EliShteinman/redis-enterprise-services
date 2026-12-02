import logging
from collections.abc import Callable
from typing import ClassVar, Self

from pydantic import BaseModel, ConfigDict, JsonValue, model_validator

from redis_enterprise_services.cluster.bodies import required_string_field
from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.rejection_kind import is_not_found
from redis_enterprise_services.cluster.waiting.crdb_tasks import CrdbTasks, undo_task_id
from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.consts.crdbs import CRDB_GUID_FIELD
from redis_enterprise_services.crdbs.crdb_repositories import CrdbRepositories
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError, CrdbTaskFailedError
from redis_enterprise_services.exceptions.saga import StepNeedsManualInterventionError
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.cluster_resources import ClusterResourcesOpener

logger: logging.Logger = logging.getLogger(name=__name__)


class CreateCrdbInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    coordinator: ClusterAddress
    members: list[ClusterAddress]
    database: DatabaseToCreate
    settings: CrdbCreationSettings
    task_id: str

    @model_validator(mode="after")
    def reject_a_coordinator_outside_the_members(self) -> Self:
        if self.coordinator not in self.members:
            raise ValueError(f"the coordinator {self.coordinator.api_url} is not one of the CRDB members")
        return self


class CreatedCrdb(BaseModel):
    guid: str


class CreateCrdbStep(SagaStep[CreateCrdbInput, CreatedCrdb]):
    def __init__(
        self, *, crdbs: CrdbRepositories, crdb_tasks: CrdbTasks, clusters: ClusterResourcesOpener
    ) -> None:
        self._crdbs: CrdbRepositories = crdbs
        self._crdb_tasks: CrdbTasks = crdb_tasks
        self._clusters: ClusterResourcesOpener = clusters

    @property
    def kind(self) -> StepKind:
        return StepKind.COMPENSATABLE

    def execute(self, *, step_input: CreateCrdbInput, keep_result: KeepResult[CreatedCrdb]) -> None:
        coordinator: ClusterConnection = self._connection(address=step_input.coordinator)
        members: list[ClusterConnection] = [self._connection(address=member) for member in step_input.members]
        self._crdb_tasks.send_or_join(
            send=lambda: self._crdbs.on(connection=coordinator).start_creation(
                members=members,
                database=step_input.database,
                settings=step_input.settings,
                task_id=step_input.task_id,
            ),
            task_id=step_input.task_id,
        )
        task: JsonValue = self._finished_task(
            step_input=step_input,
            coordinator=coordinator,
            wait=lambda: self._crdb_tasks.wait_after_send(connection=coordinator, task_id=step_input.task_id),
        )
        keep_result(result=CreatedCrdb(guid=guid_of(task=task, task_id=step_input.task_id)))

    def find_outcome(
        self,
        *,
        step_input: CreateCrdbInput,
        kept_result: CreatedCrdb | None,
        keep_result_if_none_kept: KeepResult[CreatedCrdb],
    ) -> CreatedCrdb | None:
        coordinator: ClusterConnection = self._connection(address=step_input.coordinator)
        if kept_result is not None:
            return kept_result if self._exists(coordinator=coordinator, guid=kept_result.guid) else None
        task: JsonValue | None = self._crdb_tasks.task_or_none(
            connection=coordinator, task_id=step_input.task_id
        )
        if task is None:
            self._reject_a_crdb_left_behind(
                step_input=step_input, coordinator=coordinator, why="is unknown, perhaps expired"
            )
            logger.info(msg=f"CRDB task {step_input.task_id} never ran, which leaves nothing behind")
            return None
        finished: JsonValue = self._finished_task(
            step_input=step_input,
            coordinator=coordinator,
            wait=lambda: self._crdb_tasks.finished_task(
                connection=coordinator, task=task, task_id=step_input.task_id
            ),
        )
        return CreatedCrdb(guid=guid_of(task=finished, task_id=step_input.task_id))

    def compensate(self, *, step_input: CreateCrdbInput, result: CreatedCrdb) -> None:
        logger.info(msg=f"deleting CRDB {result.guid}")
        coordinator: ClusterConnection = self._connection(address=step_input.coordinator)
        task_id: str = undo_task_id(task_id=step_input.task_id)
        try:
            self._crdb_tasks.send_or_join(
                send=lambda: self._crdbs.on(connection=coordinator).start_deletion(
                    guid=result.guid, task_id=task_id
                ),
                task_id=task_id,
            )
        except ClusterRejectedRequestError as error:
            if not is_not_found(error=error):
                raise
            logger.info(msg=f"CRDB {result.guid} is already gone")
            return
        self._crdb_tasks.wait_after_send(connection=coordinator, task_id=task_id)

    def _connection(self, *, address: ClusterAddress) -> ClusterConnection:
        return self._clusters.open(address=address).connection

    def _finished_task(
        self, *, step_input: CreateCrdbInput, coordinator: ClusterConnection, wait: Callable[[], JsonValue]
    ) -> JsonValue:
        try:
            return wait()
        except CrdbTaskFailedError:
            self._reject_a_crdb_left_behind(step_input=step_input, coordinator=coordinator, why="failed")
            raise

    def _reject_a_crdb_left_behind(
        self, *, step_input: CreateCrdbInput, coordinator: ClusterConnection, why: str
    ) -> None:
        if step_input.database.name in self._crdbs.on(connection=coordinator).list_crdb_names():
            raise StepNeedsManualInterventionError(
                message=f"CRDB task {step_input.task_id} {why}, but a CRDB named "
                f"{step_input.database.name} exists, so it may be this creation's"
            )

    def _exists(self, *, coordinator: ClusterConnection, guid: str) -> bool:
        try:
            self._crdbs.on(connection=coordinator).read(guid=guid)
        except ClusterRejectedRequestError as error:
            if not is_not_found(error=error):
                raise
            return False
        return True


def guid_of(*, task: JsonValue, task_id: str) -> str:
    return required_string_field(
        body=task,
        name=CRDB_GUID_FIELD,
        missing_message=f"CRDB task {task_id} finished without {CRDB_GUID_FIELD}",
    )
