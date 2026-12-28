from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.consts.databases import DATABASE_ACTIVE_STATUS
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.crdbs.crdb_tasks import CrdbTasks
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.databases.held_version import is_on_version, is_untouched_by_upgrade
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.steps.upgraded_version import UpgradedVersion
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import (
    CrdbTaskFailedError,
    UpdateOutcomeUnclearError,
    ValuesNotHeldError,
)
from redis_enterprise_services.saga.contract.saga_step import KeepResult
from redis_enterprise_services.steps.crdb.local_database import LocalDatabase
from redis_enterprise_services.steps.irreversible_step import IrreversibleStep
from redis_enterprise_services.steps.read_after_send import read_after_send
from redis_enterprise_services.steps.returned_outcome_step import ReturnedOutcomeStep


class UpgradeCrdbInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    guid: str
    databases: list[LocalDatabase] = Field(min_length=1)
    version: str
    task_id: str

    @property
    def coordinator(self) -> ClusterAddress:
        return self.databases[0].cluster


class SiteOutcome(BaseModel):
    api_url: str
    version: str | None
    is_upgraded: bool
    is_untouched: bool


class UpgradeCrdbStep(
    IrreversibleStep[UpgradeCrdbInput, UpgradedVersion],
    ReturnedOutcomeStep[UpgradeCrdbInput, UpgradedVersion],
):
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

    def execute(self, *, step_input: UpgradeCrdbInput, keep_result: KeepResult[UpgradedVersion]) -> None:
        failure: CrdbTaskFailedError | None = None
        try:
            self._crdb_tasks.send_and_wait(
                send=lambda: self._send(step_input=step_input),
                cluster=step_input.coordinator,
                task_id=step_input.task_id,
            )
        except CrdbTaskFailedError as error:
            failure = error
        sites: list[SiteOutcome] = read_after_send(
            read=lambda: self._site_outcomes(step_input=step_input),
            sent=f"the upgrade of CRDB {step_input.guid} to Redis {step_input.version}",
        )
        raise_unless_every_site_is_upgraded(step_input=step_input, sites=sites, failure=failure)
        keep_result(result=UpgradedVersion(version=step_input.version))

    def look_up_outcome(
        self,
        *,
        step_input: UpgradeCrdbInput,
        kept_result: UpgradedVersion | None,
    ) -> UpgradedVersion | None:
        if kept_result:
            return kept_result
        if not self._ensure_upgraded_if_sent(step_input=step_input):
            return None
        upgraded: UpgradedVersion = UpgradedVersion(version=step_input.version)
        return upgraded

    def _ensure_upgraded_if_sent(self, *, step_input: UpgradeCrdbInput) -> bool:
        failure: CrdbTaskFailedError | None = None
        try:
            if not self._crdb_tasks.finish_if_sent(
                cluster=step_input.coordinator, task_id=step_input.task_id
            ):
                return False
        except CrdbTaskFailedError as error:
            failure = error
        raise_unless_every_site_is_upgraded(
            step_input=step_input, sites=self._site_outcomes(step_input=step_input), failure=failure
        )
        return True

    def _send(self, *, step_input: UpgradeCrdbInput) -> None:
        self._crdbs.open(address=step_input.coordinator).start_upgrade(
            guid=step_input.guid, version=step_input.version, task_id=step_input.task_id
        )

    def _site_outcomes(self, *, step_input: UpgradeCrdbInput) -> list[SiteOutcome]:
        return [
            self._outcome_on(database=database, version=step_input.version)
            for database in step_input.databases
        ]

    def _outcome_on(self, *, database: LocalDatabase, version: str) -> SiteOutcome:
        held: DatabaseFields = (
            self._database_fields.open(address=database.cluster).read(uid=database.db_uid).values
        )
        return SiteOutcome(
            api_url=database.cluster.api_url,
            version=held.version,
            is_upgraded=is_on_version(database=held, version=version),
            is_untouched=held.status == DATABASE_ACTIVE_STATUS
            and is_untouched_by_upgrade(database=held, version=version),
        )


def raise_unless_every_site_is_upgraded(
    *, step_input: UpgradeCrdbInput, sites: list[SiteOutcome], failure: CrdbTaskFailedError | None
) -> None:
    if all(site.is_upgraded for site in sites) and not failure:
        return
    ending: str = f"failed ({failure.message})" if failure else "ended"
    message: str = (
        f"the upgrade of CRDB {step_input.guid} to Redis {step_input.version} {ending}, and the sites hold "
        f"{versions_text(sites=sites)}"
    )
    if all(site.is_untouched for site in sites):
        raise failure or ValuesNotHeldError(message=message)
    raise UpdateOutcomeUnclearError(message=message) from failure


def versions_text(*, sites: list[SiteOutcome]) -> str:
    return ", ".join(f"{site.version} on {site.api_url}" for site in sites)
