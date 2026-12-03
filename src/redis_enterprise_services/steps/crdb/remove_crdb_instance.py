import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.waiting.crdb_tasks import CrdbTasks
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.databases.database_presence import database_gone_or_unknown
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import CrdbTaskFailedError
from redis_enterprise_services.exceptions.saga import StepNeedsManualInterventionError
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.crdb.local_database import LocalDatabase

logger: logging.Logger = logging.getLogger(name=__name__)


class RemoveCrdbInstanceInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    coordinator: ClusterAddress
    guid: str
    instance_id: int
    local_database: LocalDatabase
    task_id: str


class RemovedInstance(BaseModel):
    instance_id: int
    already_gone: bool


class RemoveCrdbInstanceStep(SagaStep[RemoveCrdbInstanceInput, RemovedInstance]):
    def __init__(
        self,
        *,
        crdbs: CrdbRepositoryOpener,
        crdb_tasks: CrdbTasks,
        databases: ResourceRepositoryOpener[DatabaseToCreate],
    ) -> None:
        self._crdbs: CrdbRepositoryOpener = crdbs
        self._crdb_tasks: CrdbTasks = crdb_tasks
        self._databases: ResourceRepositoryOpener[DatabaseToCreate] = databases

    @property
    def kind(self) -> StepKind:
        return StepKind.PIVOT

    def execute(
        self, *, step_input: RemoveCrdbInstanceInput, keep_result: KeepResult[RemovedInstance]
    ) -> None:
        if not self._is_member(step_input=step_input):
            logger.info(msg=f"instance {step_input.instance_id} already left CRDB {step_input.guid}")
            self._keep_after_removal(step_input=step_input, already_gone=True, keep=keep_result)
            return
        try:
            self._remove(step_input=step_input)
        except CrdbTaskFailedError:
            self._reject_a_partial_removal(step_input=step_input, keep=keep_result)
            raise
        self._keep_after_removal(step_input=step_input, already_gone=False, keep=keep_result)

    def find_outcome(
        self,
        *,
        step_input: RemoveCrdbInstanceInput,
        kept_result: RemovedInstance | None,
        keep_result_if_none_kept: KeepResult[RemovedInstance],
    ) -> RemovedInstance | None:
        if kept_result is not None:
            self._reject_a_local_database_left_behind(step_input=step_input)
            return kept_result
        task: JsonValue | None = self._crdb_tasks.task_or_none(
            cluster=step_input.coordinator, task_id=step_input.task_id
        )
        if task is not None:
            try:
                self._crdb_tasks.finished_task(
                    cluster=step_input.coordinator, task=task, task_id=step_input.task_id
                )
            except CrdbTaskFailedError:
                self._reject_a_partial_removal(step_input=step_input, keep=keep_result_if_none_kept)
                raise
        if self._is_member(step_input=step_input):
            return None
        return self._keep_after_removal(
            step_input=step_input, already_gone=task is None, keep=keep_result_if_none_kept
        )

    def compensate(self, *, step_input: RemoveCrdbInstanceInput, result: RemovedInstance) -> None:
        logger.info(
            msg=f"a removal is not undone: instance {result.instance_id} stays out of CRDB {step_input.guid}"
        )

    def _remove(self, *, step_input: RemoveCrdbInstanceInput) -> None:
        coordinator: RestCrdbRepository = self._crdbs.open(address=step_input.coordinator)
        self._crdb_tasks.send_or_join(
            send=lambda: coordinator.start_instance_removal(
                guid=step_input.guid, instance_id=step_input.instance_id, task_id=step_input.task_id
            ),
            task_id=step_input.task_id,
        )
        self._crdb_tasks.wait_after_send(cluster=step_input.coordinator, task_id=step_input.task_id)

    def _reject_a_partial_removal(
        self, *, step_input: RemoveCrdbInstanceInput, keep: KeepResult[RemovedInstance]
    ) -> None:
        if not self._is_member(step_input=step_input):
            keep(result=RemovedInstance(instance_id=step_input.instance_id, already_gone=False))
            raise StepNeedsManualInterventionError(
                message=f"the removal task of instance {step_input.instance_id} failed, but the instance "
                f"left CRDB {step_input.guid}, so its local database may be half removed"
            )
        if self._local_database_state(step_input=step_input) is not False:
            raise StepNeedsManualInterventionError(
                message=f"the removal task of instance {step_input.instance_id} failed, and its local "
                f"database {step_input.local_database.db_uid} is gone or cannot be read, so the site may "
                "be half removed"
            )

    def _keep_after_removal(
        self, *, step_input: RemoveCrdbInstanceInput, already_gone: bool, keep: KeepResult[RemovedInstance]
    ) -> RemovedInstance:
        result: RemovedInstance = RemovedInstance(
            instance_id=step_input.instance_id, already_gone=already_gone
        )
        keep(result=result)
        self._reject_a_local_database_left_behind(step_input=step_input)
        return result

    def _reject_a_local_database_left_behind(self, *, step_input: RemoveCrdbInstanceInput) -> None:
        if self._local_database_state(step_input=step_input) is not True:
            local: LocalDatabase = step_input.local_database
            raise StepNeedsManualInterventionError(
                message=f"instance {step_input.instance_id} left CRDB {step_input.guid}, but its local "
                f"database {local.db_uid} on {local.cluster.api_url} is still there or cannot be read"
            )

    def _is_member(self, *, step_input: RemoveCrdbInstanceInput) -> bool:
        instance_ids: set[int] = {
            instance.id
            for instance in self._crdbs.open(address=step_input.coordinator)
            .read(guid=step_input.guid)
            .instances
        }
        return step_input.instance_id in instance_ids

    def _local_database_state(self, *, step_input: RemoveCrdbInstanceInput) -> bool | None:
        local: LocalDatabase = step_input.local_database
        return database_gone_or_unknown(databases=self._databases, cluster=local.cluster, uid=local.db_uid)
