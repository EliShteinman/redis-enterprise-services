import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.crdbs.crdb_tasks import CrdbTasks
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.databases.held_version import is_on_version
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.steps.upgraded_version import UpgradedVersion
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import (
    CrdbTaskFailedError,
    UpdateOutcomeUnclearError,
    ValuesNotHeldError,
)
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.crdb.grow_crdb_shards import LocalDatabase

logger: logging.Logger = logging.getLogger(name=__name__)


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


class UpgradeCrdbStep(SagaStep[UpgradeCrdbInput, UpgradedVersion]):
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
        try:
            self._crdb_tasks.send_and_wait(
                send=lambda: self._send(step_input=step_input),
                cluster=step_input.coordinator,
                task_id=step_input.task_id,
            )
        except CrdbTaskFailedError as error:
            self._raise_if_any_site_is_upgraded(step_input=step_input, error=error)
            raise
        keep_result(result=self._version_on_every_site(step_input=step_input))

    def find_outcome(
        self,
        *,
        step_input: UpgradeCrdbInput,
        kept_result: UpgradedVersion | None,
        keep_result_if_none_kept: KeepResult[UpgradedVersion],
    ) -> UpgradedVersion | None:
        if kept_result:
            return kept_result
        try:
            sent: bool = bool(
                self._crdb_tasks.finish_if_sent(cluster=step_input.coordinator, task_id=step_input.task_id)
            )
        except CrdbTaskFailedError as error:
            self._raise_if_any_site_is_upgraded(step_input=step_input, error=error)
            raise
        if not sent:
            return None
        upgraded: UpgradedVersion = self._version_on_every_site(step_input=step_input)
        keep_result_if_none_kept(result=upgraded)
        return upgraded

    def compensate(self, *, step_input: UpgradeCrdbInput, result: UpgradedVersion) -> None:
        logger.info(msg=f"an upgrade is not undone: CRDB {step_input.guid} stays on Redis {result.version}")

    def _send(self, *, step_input: UpgradeCrdbInput) -> None:
        self._crdbs.open(address=step_input.coordinator).start_upgrade(
            guid=step_input.guid, version=step_input.version, task_id=step_input.task_id
        )

    def _version_on_every_site(self, *, step_input: UpgradeCrdbInput) -> UpgradedVersion:
        sites: list[SiteOutcome] = self._site_outcomes(step_input=step_input)
        if not all(site.is_upgraded for site in sites):
            raise ValuesNotHeldError(
                message=f"the upgrade of CRDB {step_input.guid} to Redis {step_input.version} ended, and "
                f"the sites hold {versions_text(sites=sites)}"
            )
        return UpgradedVersion(version=step_input.version)

    def _raise_if_any_site_is_upgraded(
        self, *, step_input: UpgradeCrdbInput, error: CrdbTaskFailedError
    ) -> None:
        sites: list[SiteOutcome] = self._site_outcomes(step_input=step_input)
        if any(site.is_upgraded for site in sites):
            raise UpdateOutcomeUnclearError(
                message=f"the upgrade of CRDB {step_input.guid} to Redis {step_input.version} failed, and "
                f"the sites hold {versions_text(sites=sites)}: {error.message}"
            ) from error

    def _site_outcomes(self, *, step_input: UpgradeCrdbInput) -> list[SiteOutcome]:
        return [
            self._outcome_on(database=database, version=step_input.version)
            for database in step_input.databases
        ]

    def _outcome_on(self, *, database: LocalDatabase, version: str) -> SiteOutcome:
        held: DatabaseFields = (
            self._database_fields.open(address=database.cluster).read(uid=database.uid).values
        )
        return SiteOutcome(
            api_url=database.cluster.api_url,
            version=held.version,
            is_upgraded=is_on_version(database=held, version=version),
        )


def versions_text(*, sites: list[SiteOutcome]) -> str:
    return ", ".join(f"{site.version} on {site.api_url}" for site in sites)
