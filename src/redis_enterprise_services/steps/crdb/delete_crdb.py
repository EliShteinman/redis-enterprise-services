import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.rejection_kind import is_gone
from redis_enterprise_services.crdbs.crdb_deletion import CrdbDeletion
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import CrdbTaskFailedError
from redis_enterprise_services.exceptions.saga import StepNeedsManualInterventionError
from redis_enterprise_services.resources.resource_kind import ResourceKind
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.cluster_resources import ClusterResourcesOpener

logger: logging.Logger = logging.getLogger(name=__name__)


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


class DeleteCrdbStep(SagaStep[DeleteCrdbInput, DeletedCrdb]):
    def __init__(
        self,
        *,
        crdb_deletion: CrdbDeletion,
        databases: ResourceKind[DatabaseToCreate],
        clusters: ClusterResourcesOpener,
    ) -> None:
        self._crdb_deletion: CrdbDeletion = crdb_deletion
        self._databases: ResourceKind[DatabaseToCreate] = databases
        self._clusters: ClusterResourcesOpener = clusters

    @property
    def kind(self) -> StepKind:
        return StepKind.PIVOT

    def execute(self, *, step_input: DeleteCrdbInput, keep_result: KeepResult[DeletedCrdb]) -> None:
        try:
            already_gone: bool = self._crdb_deletion.delete(
                coordinator=self._coordinator(step_input=step_input),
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
        if kept_result is not None:
            return kept_result
        if not self._crdb_deletion.is_gone(
            coordinator=self._coordinator(step_input=step_input), guid=step_input.guid
        ):
            return None
        return self._keep_what_the_delete_left(
            step_input=step_input, already_gone=False, keep=keep_result_if_none_kept
        )

    def compensate(self, *, step_input: DeleteCrdbInput, result: DeletedCrdb) -> None:
        logger.info(msg=f"a deletion is not undone: CRDB {step_input.name} stays deleted")

    def _reject_a_partial_delete(self, *, step_input: DeleteCrdbInput) -> None:
        not_known_to_exist: list[int] = [
            local.db_uid for local in step_input.local_databases if not self._is_known_to_exist(local=local)
        ]
        if not_known_to_exist:
            raise StepNeedsManualInterventionError(
                message=f"the delete task of CRDB {step_input.guid} failed, and the local databases "
                f"{not_known_to_exist} are gone or cannot be read, so the CRDB may be half deleted"
            )

    def _keep_what_the_delete_left(
        self, *, step_input: DeleteCrdbInput, already_gone: bool, keep: KeepResult[DeletedCrdb]
    ) -> DeletedCrdb:
        not_known_gone: list[LocalDatabase] = [
            local for local in step_input.local_databases if not self._is_known_gone(local=local)
        ]
        result: DeletedCrdb = DeletedCrdb(
            guid=step_input.guid,
            name=step_input.name,
            already_gone=already_gone,
            local_databases_not_known_gone=not_known_gone,
        )
        keep(result=result)
        if not_known_gone:
            raise StepNeedsManualInterventionError(
                message=f"CRDB {step_input.guid} is deleted, but the local databases "
                f"{[local.db_uid for local in not_known_gone]} are still there or cannot be read"
            )
        return result

    def _is_known_gone(self, *, local: LocalDatabase) -> bool:
        try:
            return self._is_gone(local=local)
        except RedisEnterpriseServicesError as error:
            logger.warning(
                msg=f"local database {local.db_uid} on {local.cluster.api_url} cannot be read: {error}"
            )
            return False

    def _is_known_to_exist(self, *, local: LocalDatabase) -> bool:
        try:
            return not self._is_gone(local=local)
        except RedisEnterpriseServicesError as error:
            logger.warning(
                msg=f"local database {local.db_uid} on {local.cluster.api_url} cannot be read: {error}"
            )
            return False

    def _is_gone(self, *, local: LocalDatabase) -> bool:
        return is_gone(
            call=lambda: (
                self._clusters.open(address=local.cluster)
                .of_kind(kind=self._databases)
                .read_created(uid=local.db_uid)
            )
        )

    def _coordinator(self, *, step_input: DeleteCrdbInput) -> ClusterConnection:
        return self._clusters.open(address=step_input.coordinator).connection
