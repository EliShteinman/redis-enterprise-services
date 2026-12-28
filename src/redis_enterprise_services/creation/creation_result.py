import logging
from operator import is_not_none
from uuid import UUID

from pydantic import ValidationError

from redis_enterprise_services.commands.database_results import (
    active_active_cluster_result,
    active_active_result,
    created_resource,
    database_read,
    database_result,
    site_cluster_result,
)
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource
from redis_enterprise_services.dtos.cluster.stored_objects import StoredAcl
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot, CrdbInstanceSettings
from redis_enterprise_services.dtos.steps.created_crdb import CreatedCrdb
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.operations.operation import Operation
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
)
from redis_enterprise_services.planning.site import Site, SiteKeys, Sites
from redis_enterprise_services.planning.spec.database_spec import (
    ActiveActiveSpec,
    DatabaseSpec,
    DatabaseUserSpec,
)
from redis_enterprise_services.planning.user_resources import (
    UserResourceNaming,
    UserResources,
    resources_of_users,
)
from redis_enterprise_services.resources.models import NewAcl
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepRecord

logger: logging.Logger = logging.getLogger(name=__name__)


def created_database_result(
    *,
    site: Site,
    spec: DatabaseSpec,
    record: SagaRecord,
    resource_naming: UserResourceNaming,
) -> DatabaseResult:
    return database_result(
        cluster=site.cluster,
        database_fields=database_read(record=record, keys=site.keys),
        permissions=created_permissions(
            record=record, spec=spec, resource_naming=resource_naming, keys=site.keys
        ),
    )


def created_permissions(
    *, record: SagaRecord, spec: DatabaseSpec, resource_naming: UserResourceNaming, keys: SiteKeys
) -> list[DatabasePermissionResult]:
    return [
        created_permission(record=record, user=user, resources=resources)
        for user, resources in zip(
            spec.users, resources_of_users(resource_naming=resource_naming, spec=spec, keys=keys), strict=True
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


def created_crdb_guid(*, record: SagaRecord) -> str:
    return record.result_of(key=CRDB_STEP_KEY, result_type=CreatedCrdb).guid


def created_crdb_guid_or_none(*, record: SagaRecord) -> UUID | None:
    guid: str | None = created_crdb_guid_unless_missing(record=record)
    return crdb_guid_unless_malformed(guid=guid) if is_not_none(guid) else None


def created_crdb_guid_unless_missing(*, record: SagaRecord) -> str | None:
    crdb_step: StepRecord | None = record.find_step(key=CRDB_STEP_KEY)
    if not crdb_step:
        return None
    try:
        return CreatedCrdb.model_validate(obj=crdb_step.result).guid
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
