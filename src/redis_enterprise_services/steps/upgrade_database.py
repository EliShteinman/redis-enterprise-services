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
from redis_enterprise_services.steps.read_after_send import read_after_send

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
        action_uid: str = self._start(step_input=step_input)
        sent: str = f"the upgrade of database {step_input.uid} to Redis {step_input.version}"
        failure: ClusterActionFailedError | None = read_after_send(
            read=lambda: self._failure_of(step_input=step_input, action_uid=action_uid), sent=sent
        )
        held: DatabaseFields = (
            self._active_after_failure(step_input=step_input, failure=failure)
            if failure
            else read_after_send(read=lambda: self._active_database(step_input=step_input), sent=sent)
        )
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

    def _start(self, *, step_input: UpgradeDatabaseInput) -> str:
        started: ActionStarted = self._repositories.open(address=step_input.cluster).start_upgrade(
            uid=step_input.uid, version=step_input.version
        )
        if not started.action_uid:
            raise UpdateUnconfirmedError(
                message=f"the upgrade of database {step_input.uid} was accepted without an action to follow"
            )
        return started.action_uid

    def _failure_of(
        self, *, step_input: UpgradeDatabaseInput, action_uid: str
    ) -> ClusterActionFailedError | None:
        try:
            self._upgrade_waiter.wait_for_pending_update(cluster=step_input.cluster, action_uid=action_uid)
        except ClusterActionFailedError as error:
            return error
        return None

    def _active_database(self, *, step_input: UpgradeDatabaseInput) -> DatabaseFields:
        return self._activation_waiter.wait_until_active(
            cluster=step_input.cluster, uid=step_input.uid
        ).values

    def _active_after_failure(
        self, *, step_input: UpgradeDatabaseInput, failure: ClusterActionFailedError
    ) -> DatabaseFields:
        try:
            return self._active_database(step_input=step_input)
        except RedisEnterpriseServicesError as error:
            raise UpdateOutcomeUnclearError(
                message=f"the upgrade of database {step_input.uid} failed ({failure.message}), and the "
                f"database could not be read as active: {error.message}",
                cluster=failure.cluster,
            ) from failure


def raise_unless_upgraded(
    *, step_input: UpgradeDatabaseInput, held: DatabaseFields, failure: ClusterActionFailedError | None
) -> None:
    if is_on_version(database=held, version=step_input.version) and not failure:
        return
    ending: str = f"failed ({failure.message})" if failure else "ended"
    message: str = (
        f"the upgrade of database {step_input.uid} to Redis {step_input.version} {ending}, and it is on "
        f"Redis {held.version}"
    )
    if is_untouched_by_upgrade(database=held, version=step_input.version):
        raise failure or ValuesNotHeldError(message=message)
    raise UpdateOutcomeUnclearError(message=message) from failure
