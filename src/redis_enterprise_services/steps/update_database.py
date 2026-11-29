import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.cluster.models import ClusterAddress, ClusterTarget
from redis_enterprise_services.config.redis_api.redis_api_settings import DatabaseSettings
from redis_enterprise_services.databases.models import DatabaseFieldsSnapshot
from redis_enterprise_services.databases.polling_database_waiter import PollingDatabaseWaiter
from redis_enterprise_services.databases.rest_database_fields_repository import RestDatabaseFieldsRepository
from redis_enterprise_services.enums.database import HeldValues
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import UnrestorableFieldsError, UpdateOutcomeUnclearError
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.held_values import held_values

logger: logging.Logger = logging.getLogger(name=__name__)


class UpdateDatabaseInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    uid: int
    values: dict[str, JsonValue]


class UpdateDatabaseStep(SagaStep[UpdateDatabaseInput, DatabaseFieldsSnapshot]):
    def __init__(
        self,
        *,
        repository: RestDatabaseFieldsRepository,
        activation_waiter: PollingDatabaseWaiter,
        target_resolver: ClusterTargetResolver,
        settings: DatabaseSettings,
    ) -> None:
        self._repository: RestDatabaseFieldsRepository = repository
        self._activation_waiter: PollingDatabaseWaiter = activation_waiter
        self._target_resolver: ClusterTargetResolver = target_resolver
        self._order_insensitive_fields: frozenset[str] = settings.order_insensitive_fields

    @property
    def kind(self) -> StepKind:
        return StepKind.COMPENSATABLE

    def execute(
        self, *, step_input: UpdateDatabaseInput, keep_result: KeepResult[DatabaseFieldsSnapshot]
    ) -> None:
        snapshot: DatabaseFieldsSnapshot = self._read_fields(
            step_input=step_input, field_names=list(step_input.values)
        )
        reject_fields_missing_from_snapshot(step_input=step_input, snapshot=snapshot)
        keep_result(result=snapshot)
        self._apply_values(
            step_input=step_input, values=step_input.values, cluster_state_id=snapshot.cluster_state_id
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
        current: DatabaseFieldsSnapshot = self._read_fields(
            step_input=step_input, field_names=list(step_input.values)
        )
        match self._held_values(current=current, step_input=step_input, old_values=kept_result.values):
            case HeldValues.NEW | HeldValues.BOTH:
                self._activation_waiter.wait_until_active(
                    target=self._target(step_input=step_input), uid=step_input.uid
                )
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
        current: DatabaseFieldsSnapshot = self._read_fields(
            step_input=step_input, field_names=list(result.values)
        )
        match self._held_values(current=current, step_input=step_input, old_values=result.values):
            case HeldValues.OLD | HeldValues.BOTH:
                logger.info(msg=f"database {step_input.uid} already has its old values")
            case HeldValues.NEW:
                self._apply_values(
                    step_input=step_input, values=result.values, cluster_state_id=current.cluster_state_id
                )
            case HeldValues.NEITHER:
                raise UpdateOutcomeUnclearError(
                    message=f"database {step_input.uid} changed after the update, "
                    "not restored over that change"
                )

    def _held_values(
        self,
        *,
        current: DatabaseFieldsSnapshot,
        step_input: UpdateDatabaseInput,
        old_values: dict[str, JsonValue],
    ) -> HeldValues:
        return held_values(
            current=current.values,
            new_values=step_input.values,
            old_values=old_values,
            order_insensitive_fields=self._order_insensitive_fields,
        )

    def _read_fields(
        self, *, step_input: UpdateDatabaseInput, field_names: list[str]
    ) -> DatabaseFieldsSnapshot:
        database: DatabaseFieldsSnapshot = self._repository.read(
            target=self._target(step_input=step_input), uid=step_input.uid
        )
        return only_fields(snapshot=database, field_names=field_names)

    def _apply_values(
        self, *, step_input: UpdateDatabaseInput, values: dict[str, JsonValue], cluster_state_id: int
    ) -> None:
        target: ClusterTarget = self._target(step_input=step_input)
        self._repository.update_fields_if_state_unchanged(
            target=target, uid=step_input.uid, values=values, cluster_state_id=cluster_state_id
        )
        self._activation_waiter.wait_until_active(target=target, uid=step_input.uid)

    def _target(self, *, step_input: UpdateDatabaseInput) -> ClusterTarget:
        return self._target_resolver.target_for(address=step_input.cluster)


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
