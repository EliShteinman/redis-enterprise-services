from uuid import UUID

from pydantic import JsonValue

from redis_enterprise_services.commands.database_results import (
    active_active_cluster_result,
    crdb_result,
    database_cluster_result,
)
from redis_enterprise_services.consts.cluster_api import MEMORY_SIZE_FIELD, NAME_FIELD
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot
from redis_enterprise_services.dtos.steps.permissions_snapshot import PermissionsSnapshot
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveDatabaseResult,
)
from redis_enterprise_services.operations.results.database_result import (
    DatabaseClusterResult,
    DatabasePermissionResult,
)
from redis_enterprise_services.planning.keys import (
    READ_CRDB_STEP_KEY,
    READ_DATABASE_STEP_KEY,
    READ_PERMISSIONS_STEP_KEY,
)
from redis_enterprise_services.planning.site import Site, SiteKeys
from redis_enterprise_services.saga.contract.saga_record import SagaRecord


def read_cluster_result(
    *, cluster: ConfiguredCluster, record: SagaRecord, keys: SiteKeys, passwords: dict[str, str]
) -> DatabaseClusterResult:
    return database_cluster_result(
        cluster=cluster,
        database=database_read(record=record, keys=keys),
        permissions=[
            DatabasePermissionResult(**read.model_dump(), user_password=passwords.get(read.user_name))
            for read in PermissionsSnapshot.model_validate(
                obj=record.step(key=keys.of(step_key=READ_PERMISSIONS_STEP_KEY)).result
            ).permissions
        ],
    )


def database_read(*, record: SagaRecord, keys: SiteKeys) -> dict[str, JsonValue]:
    return DatabaseFieldsSnapshot.model_validate(
        obj=record.step(key=keys.of(step_key=READ_DATABASE_STEP_KEY)).result
    ).values


def active_active_read_result(
    *, guid: UUID, sites: list[Site], record: SagaRecord, passwords_by_fqdn: dict[str, dict[str, str]]
) -> ActiveActiveDatabaseResult:
    crdb: CrdbConfigSnapshot = CrdbConfigSnapshot.model_validate(
        obj=record.step(key=READ_CRDB_STEP_KEY).result
    )
    first: dict[str, JsonValue] = database_read(record=record, keys=sites[0].keys)
    return ActiveActiveDatabaseResult.model_validate(
        obj={
            "kind": DatabaseKind.ACTIVE_ACTIVE,
            "name": first[NAME_FIELD],
            "memory_size": first[MEMORY_SIZE_FIELD],
            "crdb": crdb_result(guid=guid, crdb=crdb),
            "clusters": [
                active_active_cluster_result(
                    cluster=site.cluster,
                    instances=crdb.instances,
                    cluster_result=read_cluster_result(
                        cluster=site.cluster,
                        record=record,
                        keys=site.keys,
                        passwords=passwords_by_fqdn.get(site.cluster.fqdn, {}),
                    ),
                )
                for site in sites
            ],
        }
    )
