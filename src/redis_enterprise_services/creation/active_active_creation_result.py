from uuid import UUID

from redis_enterprise_services.commands.crdb_results import active_active_result
from redis_enterprise_services.commands.database_results import SiteDatabase
from redis_enterprise_services.creation.created_crdb_guid import created_crdb_guid
from redis_enterprise_services.creation.creation_result import created_permissions
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveDatabaseResult,
)
from redis_enterprise_services.planning.keys import READ_CRDB_STEP_KEY, READ_DATABASE_STEP_KEY
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.site import Site, Sites
from redis_enterprise_services.planning.spec.database_spec import ActiveActiveSpec
from redis_enterprise_services.saga.contract.saga_record import SagaRecord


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


def database_read_on(*, site: Site, record: SagaRecord) -> DatabaseFields:
    return record.result_of(
        key=site.keys.of(step_key=READ_DATABASE_STEP_KEY), result_type=DatabaseFieldsSnapshot
    ).values
