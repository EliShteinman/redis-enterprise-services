import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.crdbs.crdb_tasks import CrdbTasks
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.databases.database_presence import read_database_presence
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.crdb_task import CrdbTask
from redis_enterprise_services.dtos.cluster.stored_objects import StoredDatabase
from redis_enterprise_services.dtos.steps.removed_instance import RemovedInstance
from redis_enterprise_services.enums.database import DatabasePresence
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


class RemoveCrdbInstanceStep(SagaStep[RemoveCrdbInstanceInput, RemovedInstance]):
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
        if kept_result:
            self._reject_a_local_database_left_behind(step_input=step_input)
            return kept_result
        task: CrdbTask | None = self._finished_task_if_sent(
            step_input=step_input, keep=keep_result_if_none_kept
        )
        if self._is_member(step_input=step_input):
            return None
        return self._keep_after_removal(
            step_input=step_input, already_gone=not task, keep=keep_result_if_none_kept
        )

    def compensate(self, *, step_input: RemoveCrdbInstanceInput, result: RemovedInstance) -> None:
        logger.info(
            msg=f"a removal is not undone: instance {result.instance_id} stays out of CRDB {step_input.guid}"
        )

    def _remove(self, *, step_input: RemoveCrdbInstanceInput) -> None:
        coordinator: RestCrdbRepository = self._crdbs.open(address=step_input.coordinator)
        self._crdb_tasks.send_and_wait(
            send=lambda: coordinator.start_instance_removal(
                guid=step_input.guid, instance_id=step_input.instance_id, task_id=step_input.task_id
            ),
            cluster=step_input.coordinator,
            task_id=step_input.task_id,
        )

    def _finished_task_if_sent(
        self, *, step_input: RemoveCrdbInstanceInput, keep: KeepResult[RemovedInstance]
    ) -> CrdbTask | None:
        try:
            return self._crdb_tasks.finish_if_sent(cluster=step_input.coordinator, task_id=step_input.task_id)
        except CrdbTaskFailedError:
            self._reject_a_partial_removal(step_input=step_input, keep=keep)
            raise

    def _reject_a_partial_removal(
        self, *, step_input: RemoveCrdbInstanceInput, keep: KeepResult[RemovedInstance]
    ) -> None:
        if not self._is_member(step_input=step_input):
            keep(result=RemovedInstance(instance_id=step_input.instance_id, already_gone=False))
            raise left_after_failed_removal_error(instance_id=step_input.instance_id, guid=step_input.guid)
        if self._presence_of(local=step_input.local_database) is not DatabasePresence.EXISTS:
            raise half_removed_site_error(
                instance_id=step_input.instance_id, db_uid=step_input.local_database.db_uid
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
        if self._presence_of(local=step_input.local_database) is not DatabasePresence.GONE:
            raise local_database_left_behind_error(
                instance_id=step_input.instance_id, guid=step_input.guid, local=step_input.local_database
            )

    def _is_member(self, *, step_input: RemoveCrdbInstanceInput) -> bool:
        instance_ids: set[int] = {
            instance.id
            for instance in self._crdbs.open(address=step_input.coordinator)
            .read(guid=step_input.guid)
            .instances
        }
        return step_input.instance_id in instance_ids

    def _presence_of(self, *, local: LocalDatabase) -> DatabasePresence:
        return read_database_presence(databases=self._databases, cluster=local.cluster, uid=local.db_uid)


def left_after_failed_removal_error(*, instance_id: int, guid: str) -> StepNeedsManualInterventionError:
    return StepNeedsManualInterventionError(
        message=f"the removal task of instance {instance_id} failed, but the instance "
        f"left CRDB {guid}, so its local database may be half removed"
    )


def half_removed_site_error(*, instance_id: int, db_uid: int) -> StepNeedsManualInterventionError:
    return StepNeedsManualInterventionError(
        message=f"the removal task of instance {instance_id} failed, and its local "
        f"database {db_uid} is gone or cannot be read, so the site may be half removed"
    )


def local_database_left_behind_error(
    *, instance_id: int, guid: str, local: LocalDatabase
) -> StepNeedsManualInterventionError:
    return StepNeedsManualInterventionError(
        message=f"instance {instance_id} left CRDB {guid}, but its local "
        f"database {local.db_uid} on {local.cluster.api_url} is still there or cannot be read"
    )
