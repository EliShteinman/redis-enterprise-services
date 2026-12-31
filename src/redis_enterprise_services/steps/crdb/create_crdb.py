import logging
from typing import ClassVar, Self

from pydantic import BaseModel, ConfigDict, model_validator

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.rejection_kind import is_not_found
from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.consts.crdbs import CRDB_GUID_FIELD
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.crdbs.crdb_tasks import CrdbTasks, undo_task_id
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.crdb_task import CrdbTask
from redis_enterprise_services.dtos.steps.created_crdb import CreatedCrdb
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import (
    ClusterRejectedRequestError,
    CrdbTaskFailedError,
    UnreadableClusterResponseError,
)
from redis_enterprise_services.saga.contract.saga_step import KeepResult
from redis_enterprise_services.steps.crdb.crdb_left_behind import (
    SentCrdbCreation,
    ensure_a_failed_task_left_no_crdb,
    ensure_a_failed_task_surely_left_no_crdb,
    ensure_an_unknown_task_left_no_crdb,
)
from redis_enterprise_services.steps.returned_outcome_step import ReturnedOutcomeStep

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

    @property
    def sent_creation(self) -> SentCrdbCreation:
        return SentCrdbCreation(coordinator=self.coordinator, name=self.database.name, task_id=self.task_id)


class CreateCrdbStep(ReturnedOutcomeStep[CreateCrdbInput, CreatedCrdb]):
    def __init__(self, *, crdbs: CrdbRepositoryOpener, crdb_tasks: CrdbTasks) -> None:
        self._crdbs: CrdbRepositoryOpener = crdbs
        self._crdb_tasks: CrdbTasks = crdb_tasks

    @property
    def kind(self) -> StepKind:
        return StepKind.COMPENSATABLE

    def execute(self, *, step_input: CreateCrdbInput, keep_result: KeepResult[CreatedCrdb]) -> None:
        try:
            task: CrdbTask = self._send_creation_and_wait(step_input=step_input)
        except CrdbTaskFailedError as task_error:
            ensure_a_failed_task_surely_left_no_crdb(
                crdbs=self._crdbs, creation=step_input.sent_creation, task_error=task_error
            )
            raise
        keep_result(result=created_crdb(task=task, task_id=step_input.task_id))

    def look_up_outcome(
        self,
        *,
        step_input: CreateCrdbInput,
        kept_result: CreatedCrdb | None,
    ) -> CreatedCrdb | None:
        if kept_result:
            return (
                kept_result
                if self._exists(coordinator=step_input.coordinator, guid=kept_result.guid)
                else None
            )
        return self._outcome_of_sent_task(step_input=step_input)

    def compensate(self, *, step_input: CreateCrdbInput, result: CreatedCrdb) -> None:
        logger.info(msg=f"deleting CRDB {result.guid}")
        self._delete_unless_gone(
            coordinator=step_input.coordinator,
            guid=result.guid,
            task_id=undo_task_id(task_id=step_input.task_id),
        )

    def _send_creation_and_wait(self, *, step_input: CreateCrdbInput) -> CrdbTask:
        coordinator: RestCrdbRepository = self._crdbs.open(address=step_input.coordinator)
        return self._crdb_tasks.send_and_wait(
            send=lambda: coordinator.start_creation(
                members=step_input.members,
                database=step_input.database,
                settings=step_input.settings,
                task_id=step_input.task_id,
            ),
            cluster=step_input.coordinator,
            task_id=step_input.task_id,
        )

    def _outcome_of_sent_task(self, *, step_input: CreateCrdbInput) -> CreatedCrdb | None:
        task: CrdbTask | None = self._finished_task_if_sent(step_input=step_input)
        if not task:
            ensure_an_unknown_task_left_no_crdb(crdbs=self._crdbs, creation=step_input.sent_creation)
            logger.info(msg=f"CRDB task {step_input.task_id} never ran, which leaves nothing behind")
            return None
        return created_crdb(task=task, task_id=step_input.task_id)

    def _finished_task_if_sent(self, *, step_input: CreateCrdbInput) -> CrdbTask | None:
        try:
            return self._crdb_tasks.finish_if_sent(cluster=step_input.coordinator, task_id=step_input.task_id)
        except CrdbTaskFailedError:
            ensure_a_failed_task_left_no_crdb(crdbs=self._crdbs, creation=step_input.sent_creation)
            raise

    def _delete_unless_gone(self, *, coordinator: ClusterAddress, guid: str, task_id: str) -> None:
        repository: RestCrdbRepository = self._crdbs.open(address=coordinator)
        try:
            self._crdb_tasks.send_and_wait(
                send=lambda: repository.start_deletion(guid=guid, task_id=task_id),
                cluster=coordinator,
                task_id=task_id,
            )
        except ClusterRejectedRequestError as error:
            if not is_not_found(error=error):
                raise
            logger.info(msg=f"CRDB {guid} is already gone")

    def _exists(self, *, coordinator: ClusterAddress, guid: str) -> bool:
        try:
            self._crdbs.open(address=coordinator).read(guid=guid)
        except ClusterRejectedRequestError as error:
            if not is_not_found(error=error):
                raise
            return False
        return True


def created_crdb(*, task: CrdbTask, task_id: str) -> CreatedCrdb:
    if not task.crdb_guid:
        raise UnreadableClusterResponseError(
            message=f"CRDB task {task_id} finished without {CRDB_GUID_FIELD}"
        )
    return CreatedCrdb(guid=task.crdb_guid)
