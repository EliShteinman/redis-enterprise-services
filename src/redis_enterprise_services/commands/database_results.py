from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError

from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.models.non_empty import NonEmptyList
from redis_enterprise_services.operations.results.database_result import (
    ClusterDatabaseResult,
    DatabaseAccessResult,
    DatabaseClusterResult,
    DatabaseEndpointResult,
    DatabasePermissionResult,
    DatabaseResult,
)
from redis_enterprise_services.saga.contract.saga_record import SagaRecord


class ReadDatabase(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(hide_input_in_errors=True)

    uid: int
    name: str
    memory_size: int
    endpoints: NonEmptyList[DatabaseEndpointResult]


def database_result(
    *, database: dict[str, JsonValue], cluster_result: DatabaseClusterResult
) -> DatabaseResult:
    read: ReadDatabase = ReadDatabase.model_validate(obj=database)
    return DatabaseResult(
        kind="single_site", name=read.name, memory_size=read.memory_size, cluster=cluster_result
    )


def database_cluster_result(
    *,
    cluster: ConfiguredCluster,
    database: dict[str, JsonValue],
    permissions: list[DatabasePermissionResult],
) -> DatabaseClusterResult:
    read: ReadDatabase = ReadDatabase.model_validate(obj=database)
    return DatabaseClusterResult(
        cluster=cluster.fqdn,
        cluster_url=cluster.api_url,
        network=cluster.network,
        site=cluster.site,
        environment=cluster.environment,
        access=DatabaseAccessResult(endpoints=read.endpoints),
        db=ClusterDatabaseResult(
            db_uid=read.uid,
            settings={name: database[name] for name in NewDatabase.model_fields},
            permissions=permissions,
        ),
    )


def created_resource(*, record: SagaRecord, step_key: str) -> CreatedResource:
    return record.result_of(key=step_key, result_type=CreatedResource)


def created_uid_or_none(*, record: SagaRecord, step_key: str) -> int | None:
    try:
        return created_resource(record=record, step_key=step_key).uid
    except ValidationError:
        return None
