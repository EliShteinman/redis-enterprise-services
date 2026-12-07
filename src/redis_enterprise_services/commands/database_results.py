from typing import ClassVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError

from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource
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
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.urls.url_format import is_same_url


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


class SiteDatabase(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ConfiguredCluster
    database_fields: dict[str, JsonValue]
    permissions: list[DatabasePermissionResult]


def active_active_result(
    *, guid: UUID, crdb: CrdbConfigSnapshot, sites: list[SiteDatabase]
) -> ActiveActiveDatabaseResult:
    first_site_database: ReadDatabase = ReadDatabase.model_validate(obj=sites[0].database_fields)
    return ActiveActiveDatabaseResult(
        kind="active_active",
        name=first_site_database.name,
        memory_size=first_site_database.memory_size,
        crdb=crdb_result(guid=guid, crdb=crdb),
        clusters=[active_active_cluster_result(site=site, instances=crdb.instances) for site in sites],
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
    *, site: SiteDatabase, instances: list[CrdbInstanceSettings]
) -> ActiveActiveClusterResult:
    instance: CrdbInstanceSettings = crdb_instance_of_cluster(cluster=site.cluster, instances=instances)
    return ActiveActiveClusterResult(
        **database_cluster_result(
            cluster=site.cluster,
            read_database=ReadDatabase.model_validate(obj=site.database_fields),
            settings=stored_settings(database_fields=site.database_fields),
            permissions=site.permissions,
        ).model_dump(),
        instance_id=instance.id,
        compression=instance.compression,
    )


def crdb_instance_of_cluster(
    *, cluster: ConfiguredCluster, instances: list[CrdbInstanceSettings]
) -> CrdbInstanceSettings:
    for instance in instances:
        if is_same_url(url=instance.cluster_url, other_url=cluster.api_url):
            return instance
    raise IncompleteClusterObjectError(message=f"the CRDB has no instance on cluster {cluster.api_url}")
