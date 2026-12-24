import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.rejection_kind import is_gone
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.crdbs.crdb_tasks import CrdbTasks
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.crdb_task import CrdbTask
from redis_enterprise_services.dtos.cluster.stored_objects import StoredDatabase
from redis_enterprise_services.dtos.steps.removed_instance import RemovedInstance
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import CrdbTaskFailedError
from redis_enterprise_services.exceptions.saga import StepNeedsManualInterventionError
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.crdb.local_database import LocalDatabase

logger: logging.Logger = logging.getLogger(name=__name__)


class PurgeCrdbInstanceInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    guid: str
    instance_id: int
    local_database: LocalDatabase
    task_id: str


class PurgeCrdbInstanceStep(SagaStep[PurgeCrdbInstanceInput, RemovedInstance]):
    def __init__(
        self,
        *,
        crdbs: CrdbRepositoryOpener,
        crdb_tasks: CrdbTasks,
        databases: ResourceRepositoryOpener[DatabaseToCreate, StoredDatabase],
    ) -> None:
        self._crdbs: CrdbRepositoryOpener = crdbs
        self._crdb_tasks: CrdbTasks = crdb_tasks
        self._databases: ResourceRepositoryOpener[DatabaseToCreate, StoredDatabase] = databases

    @property
    def kind(self) -> StepKind:
        return StepKind.PIVOT

    def execute(
        self, *, step_input: PurgeCrdbInstanceInput, keep_result: KeepResult[RemovedInstance]
    ) -> None:
        if self._is_purged(step_input=step_input):
            keep_result(result=RemovedInstance(instance_id=step_input.instance_id, already_gone=True))
            return
        try:
            self._purge(step_input=step_input)
        except CrdbTaskFailedError:
            if not self._is_purged(step_input=step_input):
                raise
        if not self._is_purged(step_input=step_input):
            raise ineffective_purge_error(step_input=step_input)
        keep_result(result=RemovedInstance(instance_id=step_input.instance_id, already_gone=False))

    def find_outcome(
        self,
        *,
        step_input: PurgeCrdbInstanceInput,
        kept_result: RemovedInstance | None,
        keep_result_if_none_kept: KeepResult[RemovedInstance],
    ) -> RemovedInstance | None:
        if kept_result:
            return kept_result
        was_sent: bool = self._was_sent(step_input=step_input)
        if not self._is_purged(step_input=step_input):
            return None
        result: RemovedInstance = RemovedInstance(
            instance_id=step_input.instance_id, already_gone=not was_sent
        )
        keep_result_if_none_kept(result=result)
        return result

    def compensate(self, *, step_input: PurgeCrdbInstanceInput, result: RemovedInstance) -> None:
        logger.info(msg=f"a purge is not undone: instance {result.instance_id} of {step_input.guid} is gone")

    def _purge(self, *, step_input: PurgeCrdbInstanceInput) -> None:
        repository: RestCrdbRepository = self._crdbs.open(address=step_input.local_database.cluster)
        self._crdb_tasks.send_and_wait(
            send=lambda: repository.start_purge(
                guid=step_input.guid, instance_id=step_input.instance_id, task_id=step_input.task_id
            ),
            cluster=step_input.local_database.cluster,
            task_id=step_input.task_id,
        )

    def _was_sent(self, *, step_input: PurgeCrdbInstanceInput) -> bool:
        try:
            task: CrdbTask | None = self._crdb_tasks.finish_if_sent(
                cluster=step_input.local_database.cluster, task_id=step_input.task_id
            )
        except CrdbTaskFailedError:
            if not self._is_purged(step_input=step_input):
                raise
            return True
        return bool(task)

    def _is_purged(self, *, step_input: PurgeCrdbInstanceInput) -> bool:
        crdb_is_gone: bool = self._crdb_is_gone(step_input=step_input)
        database_is_gone: bool = self._database_is_gone(local=step_input.local_database)
        if crdb_is_gone != database_is_gone:
            raise partial_purge_error(step_input=step_input)
        return crdb_is_gone

    def _crdb_is_gone(self, *, step_input: PurgeCrdbInstanceInput) -> bool:
        repository: RestCrdbRepository = self._crdbs.open(address=step_input.local_database.cluster)
        return is_gone(call=lambda: repository.raise_if_missing(guid=step_input.guid))

    def _database_is_gone(self, *, local: LocalDatabase) -> bool:
        return is_gone(call=lambda: self._databases.open(address=local.cluster).read(uid=local.db_uid))


def ineffective_purge_error(*, step_input: PurgeCrdbInstanceInput) -> StepNeedsManualInterventionError:
    local: LocalDatabase = step_input.local_database
    return StepNeedsManualInterventionError(
        message=f"the purge finished on {local.cluster.api_url}, but CRDB {step_input.guid} and its local "
        f"database {local.db_uid} are still there"
    )


def partial_purge_error(*, step_input: PurgeCrdbInstanceInput) -> StepNeedsManualInterventionError:
    local: LocalDatabase = step_input.local_database
    return StepNeedsManualInterventionError(
        message=f"on {local.cluster.api_url} only one of CRDB {step_input.guid} and its local database "
        f"{local.db_uid} is gone, so its purge is half done"
    )
