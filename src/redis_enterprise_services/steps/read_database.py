import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.databases.database_api import (
    ENDPOINT_FIELDS,
    ENDPOINTS_FIELD,
    ORDER_INSENSITIVE_FIELDS,
    REQUIRED_FIELDS,
)
from redis_enterprise_services.databases.models import DatabaseFieldsSnapshot
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.databases.rest_database_fields_repository import RestDatabaseFieldsRepository
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import IncompleteClusterObjectError
from redis_enterprise_services.resources.cluster_object_body import without_fields
from redis_enterprise_services.resources.resource_api import DATABASE_API
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.same_values import fields_not_holding

logger: logging.Logger = logging.getLogger(name=__name__)


class ReadDatabaseInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    uid: int
    expected_values: dict[str, JsonValue]


class ReadDatabaseStep(SagaStep[ReadDatabaseInput, DatabaseFieldsSnapshot]):
    def __init__(
        self, *, fields_reader: RestDatabaseFieldsRepository, target_resolver: ClusterTargetResolver
    ) -> None:
        self._fields_reader: RestDatabaseFieldsRepository = fields_reader
        self._target_resolver: ClusterTargetResolver = target_resolver

    @property
    def kind(self) -> StepKind:
        return StepKind.COMPENSATABLE

    def execute(
        self, *, step_input: ReadDatabaseInput, keep_result: KeepResult[DatabaseFieldsSnapshot]
    ) -> None:
        keep_result(result=self._complete_snapshot(step_input=step_input))

    def find_outcome(
        self,
        *,
        step_input: ReadDatabaseInput,
        kept_result: DatabaseFieldsSnapshot | None,
        keep_result_if_none_kept: KeepResult[DatabaseFieldsSnapshot],
    ) -> DatabaseFieldsSnapshot | None:
        return kept_result or self._complete_snapshot(step_input=step_input)

    def compensate(self, *, step_input: ReadDatabaseInput, result: DatabaseFieldsSnapshot) -> None:
        logger.info(msg=f"nothing to undo for the read of database {step_input.uid}")

    def _complete_snapshot(self, *, step_input: ReadDatabaseInput) -> DatabaseFieldsSnapshot:
        snapshot: DatabaseFieldsSnapshot = self._fields_reader.read(
            target=self._target_resolver.target_for(address=step_input.cluster), uid=step_input.uid
        )
        raise_if_values_are_missing(uid=step_input.uid, values=snapshot.values)
        raise_if_values_differ(
            uid=step_input.uid,
            values=snapshot.values,
            expected_values=step_input.expected_values,
            order_insensitive_fields=ORDER_INSENSITIVE_FIELDS,
        )
        return snapshot_without_fields(snapshot=snapshot, names=DATABASE_API.secret_fields)


def raise_if_values_are_missing(*, uid: int, values: dict[str, JsonValue]) -> None:
    missing: list[str] = missing_database_values(values=values)
    if missing:
        raise IncompleteClusterObjectError(message=f"database {uid} came back without a value for {missing}")


def raise_if_values_differ(
    *,
    uid: int,
    values: dict[str, JsonValue],
    expected_values: dict[str, JsonValue],
    order_insensitive_fields: frozenset[str],
) -> None:
    differing: list[str] = fields_not_holding(
        current=values, expected=expected_values, order_insensitive_fields=order_insensitive_fields
    )
    if differing:
        raise IncompleteClusterObjectError(
            message=f"database {uid} does not hold what was set for {differing}"
        )


def snapshot_without_fields(
    *, snapshot: DatabaseFieldsSnapshot, names: frozenset[str]
) -> DatabaseFieldsSnapshot:
    return snapshot.model_copy(update={"values": without_fields(fields=snapshot.values, names=names)})


def missing_database_values(*, values: dict[str, JsonValue]) -> list[str]:
    missing: list[str] = [
        name for name in [*NewDatabase.model_fields, *REQUIRED_FIELDS] if values.get(name) is None
    ]
    endpoints: JsonValue = values.get(ENDPOINTS_FIELD)
    if not isinstance(endpoints, list) or not endpoints:
        return [*missing, ENDPOINTS_FIELD]
    for index, endpoint in enumerate(endpoints):
        missing += [
            f"{ENDPOINTS_FIELD}[{index}].{name}"
            for name in ENDPOINT_FIELDS
            if not isinstance(endpoint, dict) or is_empty(value=endpoint.get(name))
        ]
    return missing


def is_empty(*, value: JsonValue) -> bool:
    return value is None or value == "" or value == []
