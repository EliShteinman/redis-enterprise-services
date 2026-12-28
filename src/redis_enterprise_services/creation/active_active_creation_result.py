from typing import ClassVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.commands.database_results import database_cluster_result, whole_database
from redis_enterprise_services.creation.created_crdb_guid import created_crdb_guid
from redis_enterprise_services.creation.creation_result import created_permissions
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.dtos.cluster.whole_database import WholeDatabase
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot, CrdbInstanceSettings
from redis_enterprise_services.exceptions.cluster import IncompleteClusterObjectError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveClusterResult,
    ActiveActiveDatabaseResult,
    CrdbResult,
)
from redis_enterprise_services.operations.results.crdb_database_config_result import CrdbDatabaseConfigResult
from redis_enterprise_services.operations.results.database_result import DatabasePermissionResult
from redis_enterprise_services.planning.keys import READ_CRDB_STEP_KEY, READ_DATABASE_STEP_KEY
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.site import Site, Sites
from redis_enterprise_services.planning.spec.database_spec import ActiveActiveSpec
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.urls.url_format import is_same_url


class SiteDatabase(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ConfiguredCluster
    database_fields: DatabaseFields
    permissions: list[DatabasePermissionResult]


def created_active_active_result(
    *,
    sites: Sites,
    spec: ActiveActiveSpec,
    record: SagaRecord,
    resource_naming: UserResourceNaming,
) -> ActiveActiveDatabaseResult:
    return active_active_result(
        guid=UUID(created_crdb_guid(record=record)),
        crdb=record.result_of(key=READ_CRDB_STEP_KEY, result_type=CrdbConfigSnapshot),
        sites=[
            SiteDatabase(
                cluster=site.cluster,
                database_fields=database_read_on(site=site, record=record),
                permissions=created_permissions(
                    record=record, spec=spec, resource_naming=resource_naming, keys=site.keys
                ),
            )
            for site in sites.members
        ],
    )


def active_active_result(
    *, guid: UUID, crdb: CrdbConfigSnapshot, sites: list[SiteDatabase]
) -> ActiveActiveDatabaseResult:
    first_site_database: WholeDatabase = whole_database(fields=sites[0].database_fields)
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
        default_db_config=CrdbDatabaseConfigResult.model_validate(obj=crdb.default_db_config.model_dump()),
    )


def active_active_cluster_result(
    *, site: SiteDatabase, instances: list[CrdbInstanceSettings]
) -> ActiveActiveClusterResult:
    instance: CrdbInstanceSettings = crdb_instance_of_cluster(cluster=site.cluster, instances=instances)
    return ActiveActiveClusterResult(
        **database_cluster_result(
            cluster=site.cluster,
            read_database=whole_database(fields=site.database_fields),
            permissions=site.permissions,
        ).model_dump(),
        instance_id=instance.id,
        compression=instance.compression,
    )


def database_read_on(*, site: Site, record: SagaRecord) -> DatabaseFields:
    return record.result_of(
        key=site.keys.of(step_key=READ_DATABASE_STEP_KEY), result_type=DatabaseFieldsSnapshot
    ).values


def crdb_instance_of_cluster(
    *, cluster: ConfiguredCluster, instances: list[CrdbInstanceSettings]
) -> CrdbInstanceSettings:
    for instance in instances:
        if is_same_url(url=instance.cluster_url, other_url=cluster.api_url):
            return instance
    raise IncompleteClusterObjectError(message=f"the CRDB has no instance on cluster {cluster.api_url}")
