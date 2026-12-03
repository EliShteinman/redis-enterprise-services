import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.consts.resource_apis import DATABASE_API
from redis_enterprise_services.databases.database_value_checks import (
    raise_if_values_are_missing,
    raise_if_values_differ,
)
from redis_enterprise_services.databases.snapshot_fields import snapshot_without_fields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.cluster_resources import ClusterResourcesOpener

logger: logging.Logger = logging.getLogger(name=__name__)


class ReadDatabaseInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    uid: int
    expected_values: dict[str, JsonValue]


class ReadDatabaseStep(SagaStep[ReadDatabaseInput, DatabaseFieldsSnapshot]):
    def __init__(self, *, clusters: ClusterResourcesOpener) -> None:
        self._clusters: ClusterResourcesOpener = clusters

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
        snapshot: DatabaseFieldsSnapshot = self._read_database(step_input=step_input)
        raise_if_values_are_missing(uid=step_input.uid, values=snapshot.values)
        raise_if_values_differ(
            uid=step_input.uid,
            values=snapshot.values,
            expected_values=step_input.expected_values,
        )
        return snapshot_without_fields(snapshot=snapshot, names=DATABASE_API.secret_fields)

    def _read_database(self, *, step_input: ReadDatabaseInput) -> DatabaseFieldsSnapshot:
        return self._clusters.open(address=step_input.cluster).database_fields().read(uid=step_input.uid)
