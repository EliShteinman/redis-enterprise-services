import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.databases.database_activation_waiter import DatabaseActivationWaiter
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.databases.held_version import (
    is_moving_to_version,
    is_on_version,
    is_untouched_by_upgrade,
)
from redis_enterprise_services.dtos.cluster.cluster_objects import ActionStarted
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.steps.upgraded_version import UpgradedVersion
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import (
    ClusterActionFailedError,
    UpdateOutcomeUnclearError,
    UpdateUnconfirmedError,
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
        started: ActionStarted = self._repositories.open(address=step_input.cluster).start_upgrade(
            uid=step_input.uid, version=step_input.version
        )
        failure: RedisEnterpriseServicesError | None = self._failure_of(
            step_input=step_input, started=started
        )
        held: DatabaseFields = self._active_after_upgrade(step_input=step_input, failure=failure)
        raise_unless_upgraded(step_input=step_input, held=held, failure=failure)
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
        held: DatabaseFields = self._active_database(step_input=step_input)
        if is_on_version(database=held, version=step_input.version):
            upgraded: UpgradedVersion = UpgradedVersion(version=step_input.version)
            keep_result_if_none_kept(result=upgraded)
            return upgraded
        if is_moving_to_version(database=held, version=step_input.version):
            raise UpdateUnconfirmedError(
                message=f"database {step_input.uid} took the upgrade to Redis {step_input.version}, and is "
                f"still on {held.version}"
            )
        return None

    def compensate(self, *, step_input: UpgradeDatabaseInput, result: UpgradedVersion) -> None:
        logger.info(
            msg=f"an upgrade is not undone: database {step_input.uid} stays on Redis {result.version}"
        )

    def _failure_of(
        self, *, step_input: UpgradeDatabaseInput, started: ActionStarted
    ) -> RedisEnterpriseServicesError | None:
        if not started.action_uid:
            return UpdateUnconfirmedError(message="the cluster gave no action to follow")
        try:
            self._upgrade_waiter.wait_for_pending_update(
                cluster=step_input.cluster, action_uid=started.action_uid
            )
        except RedisEnterpriseServicesError as error:
            return error
        return None

    def _active_database(self, *, step_input: UpgradeDatabaseInput) -> DatabaseFields:
        return self._activation_waiter.wait_until_active(
            cluster=step_input.cluster, uid=step_input.uid
        ).values

    def _active_after_upgrade(
        self, *, step_input: UpgradeDatabaseInput, failure: RedisEnterpriseServicesError | None
    ) -> DatabaseFields:
        try:
            return self._active_database(step_input=step_input)
        except RedisEnterpriseServicesError as error:
            raise UpdateOutcomeUnclearError(
                message=f"the upgrade of database {step_input.uid} {ending_of(failure=failure)}, and the "
                f"database could not be read as active: {error.message}",
                cluster=error.cluster,
            ) from error


def raise_unless_upgraded(
    *, step_input: UpgradeDatabaseInput, held: DatabaseFields, failure: RedisEnterpriseServicesError | None
) -> None:
    is_known_failure: bool = isinstance(failure, ClusterActionFailedError)
    if is_on_version(database=held, version=step_input.version) and not is_known_failure:
        return
    message: str = (
        f"the upgrade of database {step_input.uid} to Redis {step_input.version} "
        f"{ending_of(failure=failure)}, and it is on Redis {held.version}"
    )
    is_untouched: bool = is_untouched_by_upgrade(database=held, version=step_input.version)
    if failure and is_known_failure and is_untouched:
        raise failure
    if not failure and is_untouched:
        raise ValuesNotHeldError(message=message)
    raise UpdateOutcomeUnclearError(message=message) from failure


def ending_of(*, failure: RedisEnterpriseServicesError | None) -> str:
    return f"did not end well ({failure.message})" if failure else "ended"
