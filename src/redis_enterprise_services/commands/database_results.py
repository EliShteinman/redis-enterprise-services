from typing import ClassVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError

from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot, CrdbInstanceSettings
from redis_enterprise_services.exceptions.cluster import IncompleteClusterObjectError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.models.non_empty import NonEmptyList
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveClusterResult,
    ActiveActiveDatabaseResult,
    CrdbResult,
)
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


def active_active_result(
    *,
    guid: UUID,
    crdb: CrdbConfigSnapshot,
    first_database: dict[str, JsonValue],
    clusters: list[ActiveActiveClusterResult],
) -> ActiveActiveDatabaseResult:
    first: ReadDatabase = ReadDatabase.model_validate(obj=first_database)
    return ActiveActiveDatabaseResult(
        kind="active_active",
        name=first.name,
        memory_size=first.memory_size,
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
        default_db_config=crdb.default_db_config,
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


def database_read(*, record: SagaRecord, keys: SiteKeys) -> dict[str, JsonValue]:
    return record.result_of(
        key=keys.of(step_key=READ_DATABASE_STEP_KEY), result_type=DatabaseFieldsSnapshot
    ).values
