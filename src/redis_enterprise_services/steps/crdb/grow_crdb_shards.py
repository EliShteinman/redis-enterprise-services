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
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import CrdbTaskFailedError, UpdateOutcomeUnclearError
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.crdb.local_database import LocalDatabase
from redis_enterprise_services.steps.read_after_send import read_after_send

logger: logging.Logger = logging.getLogger(name=__name__)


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
            shards_counts: list[int | None] = read_after_send(
                read=lambda: self._shards_counts(step_input=step_input),
                sent=f"growing the shards of CRDB {step_input.guid}",
            )
            raise_if_any_site_grew(step_input=step_input, shards_counts=shards_counts, error=error)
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
            raise_if_any_site_grew(
                step_input=step_input, shards_counts=self._shards_counts(step_input=step_input), error=error
            )
            raise
        if not sent:
            return None
        grown: GrownShards = GrownShards(shards_count=step_input.shards_count)
        keep_result_if_none_kept(result=grown)
        return grown

    def compensate(self, *, step_input: GrowCrdbShardsInput, result: GrownShards) -> None:
        logger.info(msg=f"more shards are not undone: CRDB {step_input.guid} keeps {result.shards_count}")

    def _send(self, *, step_input: GrowCrdbShardsInput) -> None:
        self._crdbs.open(address=step_input.coordinator).start_update(
            guid=step_input.guid,
            change=settings_change(
                settings=CrdbSettings(database=DatabaseFields(shards_count=step_input.shards_count)),
                instance_ids=[],
            ),
            task_id=step_input.task_id,
        )

    def _shards_counts(self, *, step_input: GrowCrdbShardsInput) -> list[int | None]:
        return [
            self._database_fields.open(address=database.cluster).read(uid=database.db_uid).values.shards_count
            for database in step_input.databases
        ]


def raise_if_any_site_grew(
    *, step_input: GrowCrdbShardsInput, shards_counts: list[int | None], error: CrdbTaskFailedError
) -> None:
    if step_input.shards_count in shards_counts or len(set(shards_counts)) > 1:
        raise UpdateOutcomeUnclearError(
            message=f"growing the shards of CRDB {step_input.guid} failed, and its sites hold "
            f"{shards_counts} shards: {error.message}"
        ) from error
