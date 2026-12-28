from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.consts.resource_apis import DATABASE_API
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.databases.database_value_checks import (
    raise_if_values_are_missing,
    raise_if_values_differ,
)
from redis_enterprise_services.databases.rest_database_fields_repository import RestDatabaseFieldsRepository
from redis_enterprise_services.databases.snapshot_fields import snapshot_without_fields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.steps.read_only_step import ReadOnlyStep


class ReadDatabaseInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    uid: int
    expected_values: dict[str, JsonValue]


class ReadDatabaseStep(ReadOnlyStep[ReadDatabaseInput, DatabaseFieldsSnapshot]):
    def __init__(self, *, repositories: DatabaseFieldsRepositoryOpener) -> None:
        self._repositories: DatabaseFieldsRepositoryOpener = repositories

    def read(self, *, step_input: ReadDatabaseInput) -> DatabaseFieldsSnapshot:
        repository: RestDatabaseFieldsRepository = self._repositories.open(address=step_input.cluster)
        snapshot_with_secrets: DatabaseFieldsSnapshot = repository.read(uid=step_input.uid)
        raise_if_values_are_missing(uid=step_input.uid, values=snapshot_with_secrets.values)
        raise_if_values_differ(
            uid=step_input.uid,
            values=snapshot_with_secrets.values,
            expected_values=step_input.expected_values,
        )
        return snapshot_without_fields(snapshot=snapshot_with_secrets, names=DATABASE_API.secret_fields)
