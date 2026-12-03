import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.databases.database_activation_waiter import DatabaseActivationWaiter
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.databases.database_value_checks import raise_if_fields_are_unset
from redis_enterprise_services.databases.rest_database_fields_repository import RestDatabaseFieldsRepository
from redis_enterprise_services.databases.value_comparison import held_values
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.enums.database import HeldValues
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import UpdateOutcomeUnclearError
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)


class UpdateDatabaseInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    uid: int
    values: dict[str, JsonValue]


class UpdateDatabaseStep(SagaStep[UpdateDatabaseInput, DatabaseFieldsSnapshot]):
    def __init__(
        self, *, repositories: DatabaseFieldsRepositoryOpener, activation_waiter: DatabaseActivationWaiter
    ) -> None:
        self._repositories: DatabaseFieldsRepositoryOpener = repositories
        self._activation_waiter: DatabaseActivationWaiter = activation_waiter

    @property
    def kind(self) -> StepKind:
        return StepKind.COMPENSATABLE

    def execute(
        self, *, step_input: UpdateDatabaseInput, keep_result: KeepResult[DatabaseFieldsSnapshot]
    ) -> None:
        repository: RestDatabaseFieldsRepository = self._repositories.open(address=step_input.cluster)
        snapshot: DatabaseFieldsSnapshot = repository.read_fields(
            uid=step_input.uid, field_names=list(step_input.values)
        )
        raise_if_fields_are_unset(
            uid=step_input.uid, field_names=list(step_input.values), values=snapshot.values
        )
        keep_result(result=snapshot)
        self._apply_values(
            repository=repository,
            step_input=step_input,
            values=step_input.values,
            cluster_state_id=snapshot.cluster_state_id,
        )

    def find_outcome(
        self,
        *,
        step_input: UpdateDatabaseInput,
        kept_result: DatabaseFieldsSnapshot | None,
        keep_result_if_none_kept: KeepResult[DatabaseFieldsSnapshot],
    ) -> DatabaseFieldsSnapshot | None:
        if kept_result is None:
            return None
        current: DatabaseFieldsSnapshot = self._repositories.open(address=step_input.cluster).read_fields(
            uid=step_input.uid, field_names=list(step_input.values)
        )
        match held_values(
            current=current.values, new_values=step_input.values, old_values=kept_result.values
        ):
            case HeldValues.NEW | HeldValues.BOTH:
                self._activation_waiter.wait_until_active(cluster=step_input.cluster, uid=step_input.uid)
                return kept_result
            case HeldValues.OLD:
                return None
            case HeldValues.NEITHER:
                raise UpdateOutcomeUnclearError(
                    message=f"database {step_input.uid} holds neither the old nor the new values of "
                    f"{sorted(step_input.values)}"
                )

    def compensate(self, *, step_input: UpdateDatabaseInput, result: DatabaseFieldsSnapshot) -> None:
        logger.info(msg=f"restoring {sorted(result.values)} of database {step_input.uid}")
        repository: RestDatabaseFieldsRepository = self._repositories.open(address=step_input.cluster)
        current: DatabaseFieldsSnapshot = repository.read_fields(
            uid=step_input.uid, field_names=list(result.values)
        )
        match held_values(current=current.values, new_values=step_input.values, old_values=result.values):
            case HeldValues.OLD | HeldValues.BOTH:
                logger.info(msg=f"database {step_input.uid} already has its old values")
            case HeldValues.NEW:
                self._apply_values(
                    repository=repository,
                    step_input=step_input,
                    values=result.values,
                    cluster_state_id=current.cluster_state_id,
                )
            case HeldValues.NEITHER:
                raise UpdateOutcomeUnclearError(
                    message=f"database {step_input.uid} changed after the update, "
                    "not restored over that change"
                )

    def _apply_values(
        self,
        *,
        repository: RestDatabaseFieldsRepository,
        step_input: UpdateDatabaseInput,
        values: dict[str, JsonValue],
        cluster_state_id: int,
    ) -> None:
        repository.update_fields_if_state_unchanged(
            uid=step_input.uid, values=values, cluster_state_id=cluster_state_id
        )
        self._activation_waiter.wait_until_active(cluster=step_input.cluster, uid=step_input.uid)
