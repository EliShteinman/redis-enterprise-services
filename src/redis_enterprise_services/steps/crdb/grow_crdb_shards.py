import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.crdbs.crdb_settings import CrdbSettings, settings_change
from redis_enterprise_services.crdbs.crdb_tasks import CrdbTasks
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import CrdbTaskFailedError, UpdateOutcomeUnclearError
from redis_enterprise_services.models.database_settings import DatabaseSettings
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)


class LocalDatabase(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    uid: int


class GrowCrdbShardsInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    guid: str
    databases: list[LocalDatabase] = Field(min_length=1)
    shards_count: int
    task_id: str

    @property
    def coordinator(self) -> ClusterAddress:
        return self.databases[0].cluster


class GrownShards(BaseModel):
    shards_count: int


class GrowCrdbShardsStep(SagaStep[GrowCrdbShardsInput, GrownShards]):
    def __init__(
        self,
        *,
        crdbs: CrdbRepositoryOpener,
        database_fields: DatabaseFieldsRepositoryOpener,
        crdb_tasks: CrdbTasks,
    ) -> None:
        self._crdbs: CrdbRepositoryOpener = crdbs
        self._database_fields: DatabaseFieldsRepositoryOpener = database_fields
        self._crdb_tasks: CrdbTasks = crdb_tasks

    @property
    def kind(self) -> StepKind:
        return StepKind.PIVOT

    def execute(self, *, step_input: GrowCrdbShardsInput, keep_result: KeepResult[GrownShards]) -> None:
        try:
            self._crdb_tasks.send_and_wait(
                send=lambda: self._send(step_input=step_input),
                cluster=step_input.coordinator,
                task_id=step_input.task_id,
            )
        except CrdbTaskFailedError as error:
            self._raise_if_any_site_grew(step_input=step_input, error=error)
            raise
        keep_result(result=GrownShards(shards_count=step_input.shards_count))

    def find_outcome(
        self,
        *,
        step_input: GrowCrdbShardsInput,
        kept_result: GrownShards | None,
        keep_result_if_none_kept: KeepResult[GrownShards],
    ) -> GrownShards | None:
        if kept_result:
            return kept_result
        try:
            sent: bool = bool(
                self._crdb_tasks.finish_if_sent(cluster=step_input.coordinator, task_id=step_input.task_id)
            )
        except CrdbTaskFailedError as error:
            self._raise_if_any_site_grew(step_input=step_input, error=error)
            raise
        if not sent:
            return None
        grown: GrownShards = GrownShards(shards_count=step_input.shards_count)
        keep_result_if_none_kept(result=grown)
        return grown

    def compensate(self, *, step_input: GrowCrdbShardsInput, result: GrownShards) -> None:
        logger.info(msg=f"more shards are not undone: CRDB {step_input.guid} keeps {result.shards_count}")

    def _send(self, *, step_input: GrowCrdbShardsInput) -> None:
        self._crdbs.open(address=step_input.coordinator).start_settings_update(
            guid=step_input.guid,
            change=settings_change(
                settings=CrdbSettings(database=DatabaseSettings(shards_count=step_input.shards_count)),
                instance_ids=[],
            ),
            task_id=step_input.task_id,
        )

    def _raise_if_any_site_grew(self, *, step_input: GrowCrdbShardsInput, error: CrdbTaskFailedError) -> None:
        grown_on: list[str] = [
            database.cluster.api_url
            for database in step_input.databases
            if self._shards_count(database=database) == step_input.shards_count
        ]
        if grown_on:
            raise UpdateOutcomeUnclearError(
                message=f"growing the shards of CRDB {step_input.guid} failed after it reached {grown_on}: "
                f"{error.message}"
            ) from error

    def _shards_count(self, *, database: LocalDatabase) -> int | None:
        return DatabaseSettings.model_validate(
            obj=self._database_fields.open(address=database.cluster).read(uid=database.uid).values
        ).shards_count
