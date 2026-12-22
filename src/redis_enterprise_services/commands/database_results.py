from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.whole_database import WholeDatabase
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.models.stored_database_settings import StoredDatabaseSettings
from redis_enterprise_services.operations.results.database_result import (
    ClusterDatabaseResult,
    DatabaseAccessResult,
    DatabaseClusterResult,
    DatabaseEndpointResult,
    DatabasePermissionResult,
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
        db=ClusterDatabaseResult(
            db_uid=read_database.uid,
            settings=stored_settings(database=read_database),
            permissions=permissions,
        ),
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
