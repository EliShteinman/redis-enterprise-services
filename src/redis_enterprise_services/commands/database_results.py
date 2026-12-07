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
    *,
    cluster: ConfiguredCluster,
    database_fields: dict[str, JsonValue],
    permissions: list[DatabasePermissionResult],
) -> DatabaseResult:
    read_database: ReadDatabase = ReadDatabase.model_validate(obj=database_fields)
    return DatabaseResult(
        kind="single_site",
        name=read_database.name,
        memory_size=read_database.memory_size,
        cluster=database_cluster_result(
            cluster=cluster,
            read_database=read_database,
            settings=stored_settings(database_fields=database_fields),
            permissions=permissions,
        ),
    )


def database_cluster_result(
    *,
    cluster: ConfiguredCluster,
    read_database: ReadDatabase,
    settings: dict[str, JsonValue],
    permissions: list[DatabasePermissionResult],
) -> DatabaseClusterResult:
    return DatabaseClusterResult(
        cluster=cluster.fqdn,
        cluster_url=cluster.api_url,
        network=cluster.network,
        site=cluster.site,
        environment=cluster.environment,
        access=DatabaseAccessResult(endpoints=read_database.endpoints),
        db=ClusterDatabaseResult(db_uid=read_database.uid, settings=settings, permissions=permissions),
    )


def stored_settings(*, database_fields: dict[str, JsonValue]) -> dict[str, JsonValue]:
    return {name: database_fields[name] for name in NewDatabase.model_fields}


def created_resource(*, record: SagaRecord, step_key: str) -> CreatedResource:
    return record.result_of(key=step_key, result_type=CreatedResource)


def created_uid_or_none(*, record: SagaRecord, step_key: str) -> int | None:
    try:
        return created_resource(record=record, step_key=step_key).uid
    except ValidationError:
        return None
