from uuid import UUID

from pydantic import ValidationError

from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.dtos.cluster.whole_database import WholeDatabase
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot, CrdbInstanceSettings
from redis_enterprise_services.exceptions.cluster import IncompleteClusterObjectError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.models.stored_database_settings import StoredDatabaseSettings
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveClusterResult,
    ActiveActiveDatabaseResult,
    CrdbResult,
)
from redis_enterprise_services.operations.results.crdb_database_config_result import CrdbDatabaseConfigResult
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
from redis_enterprise_services.urls.url_format import is_same_url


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


def active_active_result(
    *,
    guid: UUID,
    crdb: CrdbConfigSnapshot,
    first_database_fields: DatabaseFields,
    clusters: list[ActiveActiveClusterResult],
) -> ActiveActiveDatabaseResult:
    first_site_database: WholeDatabase = whole_database(fields=first_database_fields)
    return ActiveActiveDatabaseResult(
        kind="active_active",
        name=first_site_database.name,
        memory_size=first_site_database.memory_size,
        crdb=crdb_result(guid=guid, crdb=crdb),
        clusters=clusters,
    )


def crdb_result(*, guid: UUID, crdb: CrdbConfigSnapshot) -> CrdbResult:
    return CrdbResult(
        guid=guid,
        causal_consistency=crdb.causal_consistency,
        encryption=crdb.encryption,
        featureset_version=crdb.featureset_version,
        protocol_version=crdb.protocol_version,
        default_db_config=CrdbDatabaseConfigResult.model_validate(obj=crdb.default_db_config.model_dump()),
    )


def active_active_cluster_result(
    *,
    cluster: ConfiguredCluster,
    instances: list[CrdbInstanceSettings],
    cluster_result: DatabaseClusterResult,
) -> ActiveActiveClusterResult:
    instance: CrdbInstanceSettings = crdb_instance_of_cluster(cluster=cluster, instances=instances)
    return ActiveActiveClusterResult(
        **cluster_result.model_dump(), instance_id=instance.id, compression=instance.compression
    )


def crdb_instance_of_cluster(
    *, cluster: ConfiguredCluster, instances: list[CrdbInstanceSettings]
) -> CrdbInstanceSettings:
    for instance in instances:
        if is_same_url(url=instance.cluster_url, other_url=cluster.api_url):
            return instance
    raise IncompleteClusterObjectError(message=f"the CRDB has no instance on cluster {cluster.api_url}")


def database_read(*, record: SagaRecord, keys: SiteKeys) -> DatabaseFields:
    return record.result_of(
        key=keys.of(step_key=READ_DATABASE_STEP_KEY), result_type=DatabaseFieldsSnapshot
    ).values
