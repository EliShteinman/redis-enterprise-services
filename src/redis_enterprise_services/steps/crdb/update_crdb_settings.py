import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.crdbs.crdb_settings import (
    CrdbSettings,
    held_settings,
    raise_if_unrestorable,
    settings_change,
)
from redis_enterprise_services.crdbs.crdb_tasks import CrdbTasks, undo_task_id
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.databases.value_comparison import fields_not_holding, held_values_of
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.enums.database import HeldValues
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import UpdateOutcomeUnclearError
from redis_enterprise_services.saga.contract.saga_step import KeepResult
from redis_enterprise_services.steps.crdb.local_database import LocalDatabase
from redis_enterprise_services.steps.returned_outcome_step import ReturnedOutcomeStep

WITHOUT_PASSWORD: DatabaseFields = DatabaseFields(authentication_redis_pass="")

logger: logging.Logger = logging.getLogger(name=__name__)


class UpdateCrdbSettingsInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    guid: str
    databases: list[LocalDatabase] = Field(min_length=1)
    instance_ids: list[int] = Field(min_length=1)
    settings: CrdbSettings
    task_id: str
    sites_are_restored_separately: bool = False

    @property
    def coordinator(self) -> ClusterAddress:
        return self.databases[0].cluster


class UpdateCrdbSettingsStep(ReturnedOutcomeStep[UpdateCrdbSettingsInput, CrdbSettings]):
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
        return StepKind.COMPENSATABLE

    def execute(self, *, step_input: UpdateCrdbSettingsInput, keep_result: KeepResult[CrdbSettings]) -> None:
        before_update: CrdbSettings = self._current(step_input=step_input)
        raise_if_unrestorable(guid=step_input.guid, held=before_update, wanted=step_input.settings)
        keep_result(result=before_update)
        self._apply(step_input=step_input, settings=step_input.settings, task_id=step_input.task_id)

    def look_up_outcome(
        self,
        *,
        step_input: UpdateCrdbSettingsInput,
        kept_result: CrdbSettings | None,
    ) -> CrdbSettings | None:
        if not kept_result:
            return None
        self._crdb_tasks.finish_if_sent(cluster=step_input.coordinator, task_id=step_input.task_id)
        match self._held(step_input=step_input, old=kept_result):
            case HeldValues.NEW | HeldValues.BOTH:
                return kept_result
            case HeldValues.OLD:
                return None
            case HeldValues.NEITHER:
                raise holds_neither_error(guid=step_input.guid)

    def compensate(self, *, step_input: UpdateCrdbSettingsInput, result: CrdbSettings) -> None:
        logger.info(msg=f"restoring the settings of CRDB {step_input.guid}")
        self._crdb_tasks.wait_if_task_or_undo_is_running(
            cluster=step_input.coordinator, task_id=step_input.task_id
        )
        match self._held(step_input=step_input, old=result):
            case HeldValues.OLD | HeldValues.BOTH:
                logger.info(msg=f"CRDB {step_input.guid} already has its old settings")
            case HeldValues.NEW:
                self._apply(
                    step_input=step_input,
                    settings=result,
                    task_id=undo_task_id(task_id=step_input.task_id),
                )
            case HeldValues.NEITHER:
                raise changed_after_update_error(guid=step_input.guid)
        if not step_input.sites_are_restored_separately:
            self._raise_if_a_site_is_not_restored(step_input=step_input, old=result)

    def _raise_if_a_site_is_not_restored(
        self, *, step_input: UpdateCrdbSettingsInput, old: CrdbSettings
    ) -> None:
        for database in step_input.databases:
            differing: list[str] = fields_not_holding(
                current=self._local_values(database=database), expected=old.database
            )
            if differing:
                raise UpdateOutcomeUnclearError(
                    message=f"CRDB {step_input.guid} has its old settings, and its database on "
                    f"{database.cluster.api_url} does not hold the old {differing}"
                )

    def _local_values(self, *, database: LocalDatabase) -> DatabaseFields:
        return self._database_fields.open(address=database.cluster).read(uid=database.db_uid).values

    def _held(self, *, step_input: UpdateCrdbSettingsInput, old: CrdbSettings) -> HeldValues:
        current: CrdbSettings = self._current(step_input=step_input)
        return held_values_of(holds_new=current == step_input.settings, holds_old=current == old)

    def _current(self, *, step_input: UpdateCrdbSettingsInput) -> CrdbSettings:
        crdb: Crdb = self._crdbs.open(address=step_input.coordinator).read(guid=step_input.guid)
        return held_settings(
            crdb=crdb, local=self._values_not_stored(step_input=step_input), wanted=step_input.settings
        )

    def _values_not_stored(self, *, step_input: UpdateCrdbSettingsInput) -> DatabaseFields:
        if step_input.sites_are_restored_separately:
            return WITHOUT_PASSWORD
        return self._local_values(database=step_input.databases[0])

    def _apply(self, *, step_input: UpdateCrdbSettingsInput, settings: CrdbSettings, task_id: str) -> None:
        self._crdb_tasks.send_and_wait(
            send=lambda: self._crdbs.open(address=step_input.coordinator).start_update(
                guid=step_input.guid,
                change=settings_change(settings=settings, instance_ids=step_input.instance_ids),
                task_id=task_id,
            ),
            cluster=step_input.coordinator,
            task_id=task_id,
        )


def holds_neither_error(*, guid: str) -> UpdateOutcomeUnclearError:
    return UpdateOutcomeUnclearError(message=f"CRDB {guid} holds neither the old nor the new settings")


def changed_after_update_error(*, guid: str) -> UpdateOutcomeUnclearError:
    return UpdateOutcomeUnclearError(
        message=f"CRDB {guid} changed after the update, not restored over that change"
    )
