from uuid import UUID

from redis_enterprise_services.commands.crdb_results import active_active_cluster_result, active_active_result
from redis_enterprise_services.commands.database_results import database_read, site_cluster_result
from redis_enterprise_services.creation.created_crdb_guid import created_crdb_guid
from redis_enterprise_services.creation.creation_result import created_permissions
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot, CrdbInstanceSettings
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveClusterResult,
    ActiveActiveDatabaseResult,
)
from redis_enterprise_services.planning.keys import READ_CRDB_STEP_KEY
from redis_enterprise_services.planning.site import Site, Sites
from redis_enterprise_services.planning.spec.database_spec import ActiveActiveSpec
from redis_enterprise_services.planning.user_resources import UserResourceNaming
from redis_enterprise_services.saga.contract.saga_record import SagaRecord


def created_active_active_result(
    *,
    sites: Sites,
    spec: ActiveActiveSpec,
    record: SagaRecord,
    resource_naming: UserResourceNaming,
) -> ActiveActiveDatabaseResult:
    crdb: CrdbConfigSnapshot = record.result_of(key=READ_CRDB_STEP_KEY, result_type=CrdbConfigSnapshot)
    return active_active_result(
        guid=UUID(created_crdb_guid(record=record)),
        crdb=crdb,
        first_database_fields=database_read(record=record, keys=sites.coordinator.keys),
        clusters=created_cluster_results(
            sites=sites, crdb=crdb, spec=spec, record=record, resource_naming=resource_naming
        ),
    )


def created_cluster_results(
    *,
    sites: Sites,
    crdb: CrdbConfigSnapshot,
    spec: ActiveActiveSpec,
    record: SagaRecord,
    resource_naming: UserResourceNaming,
) -> list[ActiveActiveClusterResult]:
    return [
        created_cluster_result(
            site=site,
            instances=crdb.instances,
            record=record,
            spec=spec,
            resource_naming=resource_naming,
        )
        for site in sites.members
    ]


def created_cluster_result(
    *,
    site: Site,
    instances: list[CrdbInstanceSettings],
    record: SagaRecord,
    spec: ActiveActiveSpec,
    resource_naming: UserResourceNaming,
) -> ActiveActiveClusterResult:
    return active_active_cluster_result(
        cluster=site.cluster,
        instances=instances,
        cluster_result=site_cluster_result(
            cluster=site.cluster,
            database_fields=database_read(record=record, keys=site.keys),
            permissions=created_permissions(
                record=record, spec=spec, resource_naming=resource_naming, keys=site.keys
            ),
        ),
    )
