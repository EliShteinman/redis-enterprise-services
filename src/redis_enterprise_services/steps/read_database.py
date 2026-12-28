from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.databases.database_value_checks import (
    raise_if_values_are_missing,
    raise_if_values_differ,
)
from redis_enterprise_services.databases.rest_database_fields_repository import RestDatabaseFieldsRepository
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.steps.read_only_step import ReadOnlyStep


class ReadDatabaseInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    uid: int
    expected_values: DatabaseFields


class ReadDatabaseStep(ReadOnlyStep[ReadDatabaseInput, DatabaseFieldsSnapshot]):
    def __init__(self, *, repositories: DatabaseFieldsRepositoryOpener) -> None:
        self._repositories: DatabaseFieldsRepositoryOpener = repositories

    def read(self, *, step_input: ReadDatabaseInput) -> DatabaseFieldsSnapshot:
        repository: RestDatabaseFieldsRepository = self._repositories.open(address=step_input.cluster)
        snapshot: DatabaseFieldsSnapshot = repository.read(uid=step_input.uid)
        raise_if_values_are_missing(uid=step_input.uid, values=snapshot.values)
        raise_if_values_differ(
            uid=step_input.uid,
            values=snapshot.values,
            expected_values=step_input.expected_values,
        )
        return snapshot


class ReadDatabaseAfterPivotStep(ReadDatabaseStep):
    @property
    def kind(self) -> StepKind:
        return StepKind.RETRIABLE
