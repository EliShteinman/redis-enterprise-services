import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.consts.databases import ORDER_INSENSITIVE_DATABASE_FIELDS
from redis_enterprise_services.databases.polling_database_waiter import PollingDatabaseWaiter
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.enums.database import HeldValues
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import UnrestorableFieldsError, UpdateOutcomeUnclearError
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.cluster_resources import ClusterResources, ClusterResourcesOpener
from redis_enterprise_services.steps.held_values import held_values

logger: logging.Logger = logging.getLogger(name=__name__)


class UpdateDatabaseInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    uid: int
    values: dict[str, JsonValue]


class UpdateDatabaseStep(SagaStep[UpdateDatabaseInput, DatabaseFieldsSnapshot]):
    def __init__(self, *, clusters: ClusterResourcesOpener, activation_waiter: PollingDatabaseWaiter) -> None:
        self._clusters: ClusterResourcesOpener = clusters
        self._activation_waiter: PollingDatabaseWaiter = activation_waiter

    @property
    def kind(self) -> StepKind:
        return StepKind.COMPENSATABLE

    def execute(
        self, *, step_input: UpdateDatabaseInput, keep_result: KeepResult[DatabaseFieldsSnapshot]
    ) -> None:
        cluster: ClusterResources = self._clusters.open(address=step_input.cluster)
        snapshot: DatabaseFieldsSnapshot = read_fields(
            cluster=cluster, uid=step_input.uid, field_names=list(step_input.values)
        )
        reject_fields_missing_from_snapshot(step_input=step_input, snapshot=snapshot)
        keep_result(result=snapshot)
        self._apply_values(
            cluster=cluster,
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
        if kept_result is None:
            return None
        cluster: ClusterResources = self._clusters.open(address=step_input.cluster)
        current: DatabaseFieldsSnapshot = read_fields(
            cluster=cluster, uid=step_input.uid, field_names=list(step_input.values)
        )
        match held_values_of(current=current, new_values=step_input.values, old_values=kept_result.values):
            case HeldValues.NEW | HeldValues.BOTH:
                self._activation_waiter.wait_until_active(connection=cluster.connection, uid=step_input.uid)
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
        cluster: ClusterResources = self._clusters.open(address=step_input.cluster)
        current: DatabaseFieldsSnapshot = read_fields(
            cluster=cluster, uid=step_input.uid, field_names=list(result.values)
        )
        match held_values_of(current=current, new_values=step_input.values, old_values=result.values):
            case HeldValues.OLD | HeldValues.BOTH:
                logger.info(msg=f"database {step_input.uid} already has its old values")
            case HeldValues.NEW:
                self._apply_values(
                    cluster=cluster,
                    uid=step_input.uid,
                    values=result.values,
                    cluster_state_id=current.cluster_state_id,
                )
            case HeldValues.NEITHER:
                raise UpdateOutcomeUnclearError(
                    message=f"database {step_input.uid} changed after the update, "
                    "not restored over that change"
                )

    def _apply_values(
        self, *, cluster: ClusterResources, uid: int, values: dict[str, JsonValue], cluster_state_id: int
    ) -> None:
        cluster.database_fields().update_fields_if_state_unchanged(
            uid=uid, values=values, cluster_state_id=cluster_state_id
        )
        self._activation_waiter.wait_until_active(connection=cluster.connection, uid=uid)


def held_values_of(
    *, current: DatabaseFieldsSnapshot, new_values: dict[str, JsonValue], old_values: dict[str, JsonValue]
) -> HeldValues:
    return held_values(
        current=current.values,
        new_values=new_values,
        old_values=old_values,
        order_insensitive_fields=ORDER_INSENSITIVE_DATABASE_FIELDS,
    )


def read_fields(*, cluster: ClusterResources, uid: int, field_names: list[str]) -> DatabaseFieldsSnapshot:
    return only_fields(snapshot=cluster.database_fields().read(uid=uid), field_names=field_names)


def reject_fields_missing_from_snapshot(
    *, step_input: UpdateDatabaseInput, snapshot: DatabaseFieldsSnapshot
) -> None:
    missing: set[str] = set(step_input.values) - set(snapshot.values)
    if missing:
        raise UnrestorableFieldsError(
            message=f"fields {sorted(missing)} are not set on database {step_input.uid}, cannot restore"
        )


def only_fields(*, snapshot: DatabaseFieldsSnapshot, field_names: list[str]) -> DatabaseFieldsSnapshot:
    return DatabaseFieldsSnapshot(
        values={name: snapshot.values[name] for name in field_names if name in snapshot.values},
        cluster_state_id=snapshot.cluster_state_id,
    )
