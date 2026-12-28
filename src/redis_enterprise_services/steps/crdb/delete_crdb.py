from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_deletion import CrdbDeletion
from redis_enterprise_services.databases.database_presence import read_database_presence
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.stored_objects import StoredDatabase
from redis_enterprise_services.enums.database import DatabasePresence
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import CrdbTaskFailedError
from redis_enterprise_services.exceptions.saga import StepNeedsManualInterventionError
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener
from redis_enterprise_services.saga.contract.saga_step import KeepResult
from redis_enterprise_services.steps.irreversible_step import IrreversibleStep


class LocalDatabase(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    db_uid: int


class DeleteCrdbInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    coordinator: ClusterAddress
    guid: str
    name: str
    task_id: str
    local_databases: list[LocalDatabase]


class DeletedCrdb(BaseModel):
    guid: str
    name: str
    already_gone: bool
    local_databases_not_known_gone: list[LocalDatabase] = Field(default_factory=list)


class DeleteCrdbStep(IrreversibleStep[DeleteCrdbInput, DeletedCrdb]):
    def __init__(
        self,
        *,
        crdb_deletion: CrdbDeletion,
        databases: ResourceRepositoryOpener[DatabaseToCreate, StoredDatabase],
    ) -> None:
        self._crdb_deletion: CrdbDeletion = crdb_deletion
        self._databases: ResourceRepositoryOpener[DatabaseToCreate, StoredDatabase] = databases

    @property
    def kind(self) -> StepKind:
        return StepKind.PIVOT

    def execute(self, *, step_input: DeleteCrdbInput, keep_result: KeepResult[DeletedCrdb]) -> None:
        try:
            already_gone: bool = self._crdb_deletion.delete(
                coordinator=step_input.coordinator,
                guid=step_input.guid,
                task_id=step_input.task_id,
            )
        except CrdbTaskFailedError:
            self._reject_a_partial_delete(step_input=step_input)
            raise
        self._keep_what_the_delete_left(step_input=step_input, already_gone=already_gone, keep=keep_result)

    def find_outcome(
        self,
        *,
        step_input: DeleteCrdbInput,
        kept_result: DeletedCrdb | None,
        keep_result_if_none_kept: KeepResult[DeletedCrdb],
    ) -> DeletedCrdb | None:
        if kept_result:
            return kept_result
        if not self._crdb_deletion.crdb_is_gone(coordinator=step_input.coordinator, guid=step_input.guid):
            return None
        return self._keep_what_the_delete_left(
            step_input=step_input, already_gone=False, keep=keep_result_if_none_kept
        )

    def _reject_a_partial_delete(self, *, step_input: DeleteCrdbInput) -> None:
        gone_or_unreadable_uids: list[int] = [
            local.db_uid
            for local in step_input.local_databases
            if self._presence_of(local=local) is not DatabasePresence.EXISTS
        ]
        if gone_or_unreadable_uids:
            raise StepNeedsManualInterventionError(
                message=f"the delete task of CRDB {step_input.guid} failed, and the local databases "
                f"{gone_or_unreadable_uids} are gone or cannot be read, so the CRDB may be half deleted"
            )

    def _keep_what_the_delete_left(
        self, *, step_input: DeleteCrdbInput, already_gone: bool, keep: KeepResult[DeletedCrdb]
    ) -> DeletedCrdb:
        not_known_gone: list[LocalDatabase] = self._databases_not_known_gone(step_input=step_input)
        result: DeletedCrdb = DeletedCrdb(
            guid=step_input.guid,
            name=step_input.name,
            already_gone=already_gone,
            local_databases_not_known_gone=not_known_gone,
        )
        keep(result=result)
        if not_known_gone:
            raise databases_left_error(guid=step_input.guid, databases=not_known_gone)
        return result

    def _databases_not_known_gone(self, *, step_input: DeleteCrdbInput) -> list[LocalDatabase]:
        return [
            local
            for local in step_input.local_databases
            if self._presence_of(local=local) is not DatabasePresence.GONE
        ]

    def _presence_of(self, *, local: LocalDatabase) -> DatabasePresence:
        return read_database_presence(databases=self._databases, cluster=local.cluster, uid=local.db_uid)


def databases_left_error(*, guid: str, databases: list[LocalDatabase]) -> StepNeedsManualInterventionError:
    return StepNeedsManualInterventionError(
        message=f"CRDB {guid} is deleted, but the local databases "
        f"{[local.db_uid for local in databases]} are still there or cannot be read"
    )
