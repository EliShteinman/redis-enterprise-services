from uuid import UUID

from redis_enterprise_services.commands.database_results import (
    SiteDatabase,
    database_cluster_result,
    whole_database,
)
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
from redis_enterprise_services.urls.url_format import is_same_url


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


def crdb_instance_of_cluster(
    *, cluster: ConfiguredCluster, instances: list[CrdbInstanceSettings]
) -> CrdbInstanceSettings:
    for instance in instances:
        if is_same_url(url=instance.cluster_url, other_url=cluster.api_url):
            return instance
    raise IncompleteClusterObjectError(message=f"the CRDB has no instance on cluster {cluster.api_url}")
