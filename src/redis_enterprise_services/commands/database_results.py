from pydantic import ValidationError

from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.dtos.cluster.whole_database import WholeDatabase
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.models.stored_database_settings import StoredDatabaseSettings
from redis_enterprise_services.operations.results.database_result import (
    ClusterDatabaseResult,
    DatabaseAccessResult,
    DatabaseClusterResult,
    DatabaseEndpointResult,
    DatabasePermissionResult,
    DatabaseResult,
)
from redis_enterprise_services.planning.keys import READ_DATABASE_STEP_KEY
from redis_enterprise_services.planning.site import SiteKeys
from redis_enterprise_services.saga.contract.saga_record import SagaRecord


def database_result(
    *,
    cluster: ConfiguredCluster,
    database_fields: DatabaseFields,
    permissions: list[DatabasePermissionResult],
) -> DatabaseResult:
    read_database: WholeDatabase = whole_database(fields=database_fields)
    return DatabaseResult(
        kind="single_site",
        name=read_database.name,
        memory_size=read_database.memory_size,
        cluster=database_cluster_result(
            cluster=cluster,
            read_database=read_database,
            permissions=permissions,
        ),
    )


def whole_database(*, fields: DatabaseFields) -> WholeDatabase:
    return WholeDatabase.model_validate(obj=fields.model_dump())


def database_cluster_result(
    *,
    cluster: ConfiguredCluster,
    read_database: WholeDatabase,
    permissions: list[DatabasePermissionResult],
) -> DatabaseClusterResult:
    return DatabaseClusterResult(
        cluster=cluster.fqdn,
        cluster_url=cluster.api_url,
        network=cluster.network,
        site=cluster.site,
        environment=cluster.environment,
        access=database_access(database=read_database),
        db=cluster_database_result(read_database=read_database, permissions=permissions),
    )


def cluster_database_result(
    *, read_database: WholeDatabase, permissions: list[DatabasePermissionResult]
) -> ClusterDatabaseResult:
    return ClusterDatabaseResult(
        db_uid=read_database.uid,
        default_user_password=read_database.authentication_redis_pass,
        settings=stored_settings(database=read_database),
        permissions=permissions,
    )


def database_access(*, database: WholeDatabase) -> DatabaseAccessResult:
    return DatabaseAccessResult(
        endpoints=[
            DatabaseEndpointResult(dns_name=endpoint.dns_name, port=endpoint.port, addr=endpoint.addr)
            for endpoint in database.endpoints
        ]
    )


def stored_settings(*, database: WholeDatabase) -> StoredDatabaseSettings:
    return StoredDatabaseSettings.model_validate(obj=database.model_dump())


def created_resource(*, record: SagaRecord, step_key: str) -> CreatedResource:
    return record.result_of(key=step_key, result_type=CreatedResource)


def created_uid_or_none(*, record: SagaRecord, step_key: str) -> int | None:
    try:
        return created_resource(record=record, step_key=step_key).uid
    except ValidationError:
        return None


def site_cluster_result(
    *,
    cluster: ConfiguredCluster,
    database_fields: DatabaseFields,
    permissions: list[DatabasePermissionResult],
) -> DatabaseClusterResult:
    return database_cluster_result(
        cluster=cluster,
        read_database=whole_database(fields=database_fields),
        permissions=permissions,
    )


def database_read(*, record: SagaRecord, keys: SiteKeys) -> DatabaseFields:
    return record.result_of(
        key=keys.of(step_key=READ_DATABASE_STEP_KEY), result_type=DatabaseFieldsSnapshot
    ).values
