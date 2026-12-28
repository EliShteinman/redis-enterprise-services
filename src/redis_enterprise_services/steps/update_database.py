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
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)


class UpdateDatabaseInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    uid: int
    values: DatabaseFields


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
        field_names: list[str] = step_input.values.filled_field_names()
        snapshot: DatabaseFieldsSnapshot = self._read_fields(
            cluster=step_input.cluster, uid=step_input.uid, field_names=field_names
        )
        raise_if_fields_are_unset(uid=step_input.uid, field_names=field_names, values=snapshot.values)
        keep_result(result=snapshot)
        self._apply_values(
            cluster=step_input.cluster,
            uid=step_input.uid,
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
        if not kept_result:
            return None
        current: DatabaseFieldsSnapshot = self._read_fields(
            cluster=step_input.cluster, uid=step_input.uid, field_names=step_input.values.filled_field_names()
        )
        database_holds: HeldValues = held_values(
            current=current.values, new_values=step_input.values, old_values=kept_result.values
        )
        match database_holds:
            case HeldValues.NEW | HeldValues.BOTH:
                self._activation_waiter.wait_until_active(cluster=step_input.cluster, uid=step_input.uid)
                return kept_result
            case HeldValues.OLD:
                return None
            case HeldValues.NEITHER:
                raise holds_neither_error(
                    uid=step_input.uid, field_names=step_input.values.filled_field_names()
                )

    def compensate(self, *, step_input: UpdateDatabaseInput, result: DatabaseFieldsSnapshot) -> None:
        logger.info(
            msg=f"restoring {sorted(result.values.filled_field_names())} of database {step_input.uid}"
        )
        current: DatabaseFieldsSnapshot = self._read_fields(
            cluster=step_input.cluster, uid=step_input.uid, field_names=result.values.filled_field_names()
        )
        database_holds: HeldValues = held_values(
            current=current.values, new_values=step_input.values, old_values=result.values
        )
        match database_holds:
            case HeldValues.OLD | HeldValues.BOTH:
                logger.info(msg=f"database {step_input.uid} already has its old values")
            case HeldValues.NEW:
                self._apply_values(
                    cluster=step_input.cluster,
                    uid=step_input.uid,
                    values=result.values,
                    cluster_state_id=current.cluster_state_id,
                )
            case HeldValues.NEITHER:
                raise changed_after_update_error(uid=step_input.uid)

    def _read_fields(
        self, *, cluster: ClusterAddress, uid: int, field_names: list[str]
    ) -> DatabaseFieldsSnapshot:
        return self._repositories.open(address=cluster).read_fields(uid=uid, field_names=field_names)

    def _apply_values(
        self, *, cluster: ClusterAddress, uid: int, values: DatabaseFields, cluster_state_id: int
    ) -> None:
        self._repositories.open(address=cluster).update_fields_if_state_unchanged(
            uid=uid, values=values, cluster_state_id=cluster_state_id
        )
        self._activation_waiter.wait_until_active(cluster=cluster, uid=uid)


def holds_neither_error(*, uid: int, field_names: list[str]) -> UpdateOutcomeUnclearError:
    return UpdateOutcomeUnclearError(
        message=f"database {uid} holds neither the old nor the new values of {sorted(field_names)}"
    )


def changed_after_update_error(*, uid: int) -> UpdateOutcomeUnclearError:
    return UpdateOutcomeUnclearError(
        message=f"database {uid} changed after the update, not restored over that change"
    )
