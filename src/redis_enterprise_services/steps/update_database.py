import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.databases.database_activation_waiter import DatabaseActivationWaiter
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.databases.database_value_checks import raise_if_fields_are_unset
from redis_enterprise_services.databases.value_comparison import held_values
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.enums.database import HeldValues
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import UpdateOutcomeUnclearError
from redis_enterprise_services.saga.contract.saga_step import KeepResult
from redis_enterprise_services.steps.returned_outcome_step import ReturnedOutcomeStep

logger: logging.Logger = logging.getLogger(name=__name__)


class UpdateDatabaseInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    uid: int
    values: DatabaseFields


class UpdateDatabaseStep(ReturnedOutcomeStep[UpdateDatabaseInput, DatabaseFieldsSnapshot]):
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
        before_update: DatabaseFieldsSnapshot = self._current(step_input=step_input)
        raise_if_fields_are_unset(
            uid=step_input.uid,
            field_names=step_input.values.filled_field_names(),
            values=before_update.values,
        )
        keep_result(result=before_update)
        self._apply(step_input=step_input, values=step_input.values, last_read=before_update)

    def look_up_outcome(
        self,
        *,
        step_input: UpdateDatabaseInput,
        kept_result: DatabaseFieldsSnapshot | None,
    ) -> DatabaseFieldsSnapshot | None:
        if not kept_result:
            return None
        current: DatabaseFieldsSnapshot = self._current(step_input=step_input)
        match held_by(current=current, step_input=step_input, old=kept_result):
            case HeldValues.NEW | HeldValues.BOTH:
                self._activation_waiter.wait_until_active(cluster=step_input.cluster, uid=step_input.uid)
                return kept_result
            case HeldValues.OLD:
                return None
            case HeldValues.NEITHER:
                raise holds_neither_error(step_input=step_input)

    def compensate(self, *, step_input: UpdateDatabaseInput, result: DatabaseFieldsSnapshot) -> None:
        logger.info(
            msg=f"restoring {sorted(result.values.filled_field_names())} of database {step_input.uid}"
        )
        current: DatabaseFieldsSnapshot = self._current(step_input=step_input)
        match held_by(current=current, step_input=step_input, old=result):
            case HeldValues.OLD | HeldValues.BOTH:
                logger.info(msg=f"database {step_input.uid} already has its old values")
            case HeldValues.NEW:
                self._apply(step_input=step_input, values=result.values, last_read=current)
            case HeldValues.NEITHER:
                raise changed_after_update_error(uid=step_input.uid)

    def _current(self, *, step_input: UpdateDatabaseInput) -> DatabaseFieldsSnapshot:
        return self._repositories.open(address=step_input.cluster).read_fields(
            uid=step_input.uid, field_names=step_input.values.filled_field_names()
        )

    def _apply(
        self, *, step_input: UpdateDatabaseInput, values: DatabaseFields, last_read: DatabaseFieldsSnapshot
    ) -> None:
        self._repositories.open(address=step_input.cluster).update_fields_if_state_unchanged(
            uid=step_input.uid, values=values, cluster_state_id=last_read.cluster_state_id
        )
        self._activation_waiter.wait_until_active(cluster=step_input.cluster, uid=step_input.uid)


def held_by(
    *, current: DatabaseFieldsSnapshot, step_input: UpdateDatabaseInput, old: DatabaseFieldsSnapshot
) -> HeldValues:
    return held_values(current=current.values, new_values=step_input.values, old_values=old.values)


def holds_neither_error(*, step_input: UpdateDatabaseInput) -> UpdateOutcomeUnclearError:
    return UpdateOutcomeUnclearError(
        message=f"database {step_input.uid} holds neither the old nor the new values of "
        f"{sorted(step_input.values.filled_field_names())}"
    )


def changed_after_update_error(*, uid: int) -> UpdateOutcomeUnclearError:
    return UpdateOutcomeUnclearError(
        message=f"database {uid} changed after the update, not restored over that change"
    )
