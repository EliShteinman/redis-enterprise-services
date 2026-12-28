import logging
from operator import is_not_none
from uuid import UUID

from pydantic import ValidationError

from redis_enterprise_services.commands.database_results import (
    active_active_cluster_result,
    active_active_result,
    created_resource,
    created_uid_or_none,
    database_result,
    site_cluster_result,
)
from redis_enterprise_services.commands.step_errors import public_code_and_message
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.dtos.cluster.stored_objects import StoredAcl
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot, CrdbInstanceSettings
from redis_enterprise_services.dtos.steps.created_crdb import CreatedCrdb
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveClusterResult,
    ActiveActiveDatabaseResult,
    AnyDatabaseResult,
)
from redis_enterprise_services.operations.results.database_result import (
    DatabasePermissionResult,
    DatabaseResult,
)
from redis_enterprise_services.planning.keys import (
    CRDB_STEP_KEY,
    READ_CRDB_STEP_KEY,
    READ_DATABASE_STEP_KEY,
)
from redis_enterprise_services.planning.planned import (
    PlannedResource,
    UserResourceNaming,
    UserResources,
    resources_of_users,
)
from redis_enterprise_services.planning.site import SINGLE_SITE_KEYS, Site, SiteKeys, Sites
from redis_enterprise_services.planning.spec.database_spec import (
    ActiveActiveSpec,
    DatabaseSpec,
    DatabaseUserSpec,
)
from redis_enterprise_services.resources.models import NewAcl
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepRecord

logger: logging.Logger = logging.getLogger(name=__name__)


def created_database_result(
    *,
    cluster: ConfiguredCluster,
    spec: DatabaseSpec,
    record: SagaRecord,
    resource_naming: UserResourceNaming,
) -> DatabaseResult:
    return database_result(
        cluster=cluster,
        database_fields=read_database_fields(record=record),
        permissions=created_permissions(
            record=record, spec=spec, resource_naming=resource_naming, keys=SINGLE_SITE_KEYS
        ),
    )


def read_database_fields(*, record: SagaRecord) -> DatabaseFields:
    return record.result_of(key=READ_DATABASE_STEP_KEY, result_type=DatabaseFieldsSnapshot).values


def created_permissions(
    *, record: SagaRecord, spec: DatabaseSpec, resource_naming: UserResourceNaming, keys: SiteKeys
) -> list[DatabasePermissionResult]:
    return [
        created_permission(
            record=record,
            user=user,
            resources=resources,
        )
        for user, resources in zip(
            spec.users,
            resources_of_users(resource_naming=resource_naming, spec=spec, keys=keys),
            strict=True,
        )
    ]


def created_permission(
    *, record: SagaRecord, user: DatabaseUserSpec, resources: UserResources
) -> DatabasePermissionResult:
    created_user: CreatedResource = created_resource(record=record, step_key=resources.user.step_key)
    created_acl: CreatedResource[StoredAcl] = record.result_of(
        key=resources.acl.step_key, result_type=CreatedResource[StoredAcl]
    )
    created_role: CreatedResource = created_resource(record=record, step_key=resources.role.step_key)
    return DatabasePermissionResult(
        user_uid=created_user.uid,
        user_name=created_user.name,
        user_password=user.password,
        acl_uid=created_acl.uid,
        acl_rule=acl_rule_of(created_acl=created_acl),
        role_uid=created_role.uid,
        role_name=created_role.name,
    )


def acl_rule_of(*, created_acl: CreatedResource[StoredAcl]) -> str:
    return NewAcl.model_validate(obj=created_acl.fields.model_dump()).acl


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
        first_database_fields=database_read_on(site=sites.coordinator, record=record),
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
            database_fields=database_read_on(site=site, record=record),
            permissions=created_permissions(
                record=record, spec=spec, resource_naming=resource_naming, keys=site.keys
            ),
        ),
    )


def database_read_on(*, site: Site, record: SagaRecord) -> DatabaseFields:
    return record.result_of(
        key=site.keys.of(step_key=READ_DATABASE_STEP_KEY), result_type=DatabaseFieldsSnapshot
    ).values


def created_crdb_guid(*, record: SagaRecord) -> str:
    return record.result_of(key=CRDB_STEP_KEY, result_type=CreatedCrdb).guid


def created_crdb_guid_or_none(*, record: SagaRecord, planned: PlannedResource) -> UUID | None:
    if planned.uid_step_key != CRDB_STEP_KEY:
        return None
    guid: str | None = created_crdb_guid_unless_missing(record=record)
    return crdb_guid_unless_malformed(guid=guid) if is_not_none(guid) else None


def created_crdb_guid_unless_missing(*, record: SagaRecord) -> str | None:
    try:
        return created_crdb_guid(record=record)
    except ValidationError:
        return None


def crdb_guid_unless_malformed(*, guid: str) -> UUID | None:
    try:
        return UUID(guid)
    except ValueError:
        logger.warning(msg=f"step {CRDB_STEP_KEY} holds {guid!r}, which is not a CRDB guid")
        return None


def succeeded_creation(*, trace_id: str, database: AnyDatabaseResult) -> Operation:
    return Operation(trace_id=trace_id, status=OperationStatus.SUCCEEDED, database=database)


def remaining_resources(*, planned: list[PlannedResource], record: SagaRecord) -> list[RemainingResource]:
    return [
        remaining_resource(planned=resource, record=record, step=step)
        for step in record.not_rolled_back_steps()
        for resource in planned
        if resource.step_key == step.key
    ]


def remaining_resource(
    *, planned: PlannedResource, record: SagaRecord, step: StepRecord
) -> RemainingResource:
    return RemainingResource(
        cluster_url=planned.cluster_url,
        resource_type=planned.resource_type,
        name=planned.name,
        uid=created_uid_or_none(record=record, step_key=planned.uid_step_key),
        crdb_guid=created_crdb_guid_or_none(record=record, planned=planned),
        last_error=public_code_and_message(error=step.last_error()),
    )
