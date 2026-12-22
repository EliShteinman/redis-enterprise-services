import logging

from redis_enterprise_services.databases.database_activation_waiter import DatabaseActivationWaiter
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.databases.value_comparison import same_values
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.update_database import UpdateDatabaseInput

logger: logging.Logger = logging.getLogger(name=__name__)


class UpdateDatabaseIrreversiblyStep(SagaStep[UpdateDatabaseInput, DatabaseFieldsSnapshot]):
    def __init__(
        self, *, repositories: DatabaseFieldsRepositoryOpener, activation_waiter: DatabaseActivationWaiter
    ) -> None:
        self._repositories: DatabaseFieldsRepositoryOpener = repositories
        self._activation_waiter: DatabaseActivationWaiter = activation_waiter

    @property
    def kind(self) -> StepKind:
        return StepKind.PIVOT

    def execute(
        self, *, step_input: UpdateDatabaseInput, keep_result: KeepResult[DatabaseFieldsSnapshot]
    ) -> None:
        before_update: DatabaseFieldsSnapshot = self._read_fields(step_input=step_input)
        self._repositories.open(address=step_input.cluster).update_fields_if_state_unchanged(
            uid=step_input.uid, values=step_input.values, cluster_state_id=before_update.cluster_state_id
        )
        keep_result(result=before_update)
        self._wait_until_active(step_input=step_input)

    def find_outcome(
        self,
        *,
        step_input: UpdateDatabaseInput,
        kept_result: DatabaseFieldsSnapshot | None,
        keep_result_if_none_kept: KeepResult[DatabaseFieldsSnapshot],
    ) -> DatabaseFieldsSnapshot | None:
        if kept_result:
            self._wait_until_active(step_input=step_input)
            return kept_result
        current: DatabaseFieldsSnapshot = self._read_fields(step_input=step_input)
        if not same_values(current=current.values, expected=step_input.values):
            return None
        self._wait_until_active(step_input=step_input)
        keep_result_if_none_kept(result=current)
        return current

    def compensate(self, *, step_input: UpdateDatabaseInput, result: DatabaseFieldsSnapshot) -> None:
        logger.info(
            msg=f"an irreversible update is not undone: database {step_input.uid} keeps "
            f"{sorted(step_input.values.set_fields())}"
        )

    def _read_fields(self, *, step_input: UpdateDatabaseInput) -> DatabaseFieldsSnapshot:
        return self._repositories.open(address=step_input.cluster).read_fields(
            uid=step_input.uid, field_names=step_input.values.set_fields()
        )

    def _wait_until_active(self, *, step_input: UpdateDatabaseInput) -> None:
        self._activation_waiter.wait_until_active(cluster=step_input.cluster, uid=step_input.uid)
