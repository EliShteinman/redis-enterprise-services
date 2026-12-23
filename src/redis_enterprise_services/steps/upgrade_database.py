import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.databases.database_activation_waiter import DatabaseActivationWaiter
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.databases.held_version import is_on_version
from redis_enterprise_services.dtos.cluster.cluster_objects import ActionStarted
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.dtos.steps.upgraded_version import UpgradedVersion
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import (
    ClusterActionFailedError,
    UpdateOutcomeUnclearError,
    ValuesNotHeldError,
)
from redis_enterprise_services.resources.resource_update_waiter import ResourceUpdateWaiter
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)


class UpgradeDatabaseInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    uid: int
    version: str


class UpgradeDatabaseStep(SagaStep[UpgradeDatabaseInput, UpgradedVersion]):
    def __init__(
        self,
        *,
        repositories: DatabaseFieldsRepositoryOpener,
        upgrade_waiter: ResourceUpdateWaiter,
        activation_waiter: DatabaseActivationWaiter,
    ) -> None:
        self._repositories: DatabaseFieldsRepositoryOpener = repositories
        self._upgrade_waiter: ResourceUpdateWaiter = upgrade_waiter
        self._activation_waiter: DatabaseActivationWaiter = activation_waiter

    @property
    def kind(self) -> StepKind:
        return StepKind.PIVOT

    def execute(self, *, step_input: UpgradeDatabaseInput, keep_result: KeepResult[UpgradedVersion]) -> None:
        self._upgrade(step_input=step_input)
        if not self._is_upgraded(step_input=step_input):
            raise ValuesNotHeldError(
                message=f"the upgrade of database {step_input.uid} ended, and it is not on Redis "
                f"{step_input.version}"
            )
        keep_result(result=UpgradedVersion(version=step_input.version))

    def find_outcome(
        self,
        *,
        step_input: UpgradeDatabaseInput,
        kept_result: UpgradedVersion | None,
        keep_result_if_none_kept: KeepResult[UpgradedVersion],
    ) -> UpgradedVersion | None:
        if kept_result:
            return kept_result
        if not self._is_upgraded(step_input=step_input):
            return None
        upgraded: UpgradedVersion = UpgradedVersion(version=step_input.version)
        keep_result_if_none_kept(result=upgraded)
        return upgraded

    def compensate(self, *, step_input: UpgradeDatabaseInput, result: UpgradedVersion) -> None:
        logger.info(
            msg=f"an upgrade is not undone: database {step_input.uid} stays on Redis {result.version}"
        )

    def _upgrade(self, *, step_input: UpgradeDatabaseInput) -> None:
        started: ActionStarted = self._repositories.open(address=step_input.cluster).start_upgrade(
            uid=step_input.uid, version=step_input.version
        )
        try:
            self._upgrade_waiter.wait_for_pending_update(
                cluster=step_input.cluster, action_uid=started.action_uid
            )
        except ClusterActionFailedError as error:
            if self._is_upgraded(step_input=step_input):
                raise UpdateOutcomeUnclearError(
                    message=f"the upgrade of database {step_input.uid} failed after it reached Redis "
                    f"{step_input.version}: {error.message}"
                ) from error
            raise

    def _is_upgraded(self, *, step_input: UpgradeDatabaseInput) -> bool:
        active: DatabaseFieldsSnapshot = self._activation_waiter.wait_until_active(
            cluster=step_input.cluster, uid=step_input.uid
        )
        return is_on_version(database=active.values, version=step_input.version)
