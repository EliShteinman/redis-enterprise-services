from typing import ClassVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.commands.crdb_results import active_active_cluster_result, active_active_result
from redis_enterprise_services.commands.database_results import database_read, site_cluster_result
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot
from redis_enterprise_services.dtos.steps.permissions_snapshot import PermissionsSnapshot
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveClusterResult,
    ActiveActiveDatabaseResult,
)
from redis_enterprise_services.operations.results.database_result import (
    DatabaseClusterResult,
    DatabasePermissionResult,
)
from redis_enterprise_services.planning.keys import (
    READ_CRDB_STEP_KEY,
    READ_PERMISSIONS_STEP_KEY,
)
from redis_enterprise_services.planning.site import Site, SiteKeys
from redis_enterprise_services.saga.contract.saga_record import SagaRecord


def read_permissions(
    *, record: SagaRecord, keys: SiteKeys, passwords: dict[str, str]
) -> list[DatabasePermissionResult]:
    read_snapshot: PermissionsSnapshot = record.result_of(
        key=keys.of(step_key=READ_PERMISSIONS_STEP_KEY), result_type=PermissionsSnapshot
    )
    return [
        DatabasePermissionResult(**read.model_dump(), user_password=passwords.get(read.user_name))
        for read in read_snapshot.permissions
    ]


def read_cluster_result(
    *, cluster: ConfiguredCluster, record: SagaRecord, keys: SiteKeys, passwords: dict[str, str]
) -> DatabaseClusterResult:
    return site_cluster_result(
        cluster=cluster,
        database_fields=database_read(record=record, keys=keys),
        permissions=read_permissions(record=record, keys=keys, passwords=passwords),
    )


class SitePasswords(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    site: Site
    passwords: dict[str, str] = Field(default_factory=dict, repr=False)


def active_active_read_result(
    *, guid: UUID, sites: list[SitePasswords], record: SagaRecord
) -> ActiveActiveDatabaseResult:
    crdb: CrdbConfigSnapshot = record.result_of(key=READ_CRDB_STEP_KEY, result_type=CrdbConfigSnapshot)
    first_site: Site = sites[0].site
    return active_active_result(
        guid=guid,
        crdb=crdb,
        first_database_fields=database_read(record=record, keys=first_site.keys),
        clusters=[read_site_result(entry=entry, crdb=crdb, record=record) for entry in sites],
    )


def read_site_result(
    *, entry: SitePasswords, crdb: CrdbConfigSnapshot, record: SagaRecord
) -> ActiveActiveClusterResult:
    return active_active_cluster_result(
        cluster=entry.site.cluster,
        instances=crdb.instances,
        cluster_result=read_cluster_result(
            cluster=entry.site.cluster, record=record, keys=entry.site.keys, passwords=entry.passwords
        ),
    )
