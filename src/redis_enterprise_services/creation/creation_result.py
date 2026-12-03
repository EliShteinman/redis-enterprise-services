import logging
from uuid import UUID

from pydantic import JsonValue, ValidationError

from redis_enterprise_services.commands.database_results import (
    active_active_cluster_result,
    crdb_result,
    created_resource,
    database_cluster_result,
)
from redis_enterprise_services.consts.cluster_api import MEMORY_SIZE_FIELD, NAME_FIELD
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveDatabaseResult,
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
from redis_enterprise_services.steps.crdb.create_crdb import CreatedCrdb
from redis_enterprise_services.steps.crdb.read_crdb import CrdbConfigSnapshot

logger: logging.Logger = logging.getLogger(name=__name__)


def created_database_result(
    *,
    site: Site,
    spec: DatabaseSpec,
    record: SagaRecord,
    resource_naming: UserResourceNaming,
) -> DatabaseResult:
    database: dict[str, JsonValue] = DatabaseFieldsSnapshot.model_validate(
        obj=record.step(key=READ_DATABASE_STEP_KEY).result
    ).values
    return DatabaseResult.model_validate(
        obj={
            "kind": DatabaseKind.SINGLE_SITE,
            "name": database[NAME_FIELD],
            "memory_size": database[MEMORY_SIZE_FIELD],
            "cluster": database_cluster_result(
                cluster=site.cluster,
                database=database,
                permissions=created_permissions(
                    record=record, spec=spec, resource_naming=resource_naming, keys=site.keys
                ),
            ),
        }
    )


def created_permissions(
    *, record: SagaRecord, spec: DatabaseSpec, resource_naming: UserResourceNaming, keys: SiteKeys
) -> list[DatabasePermissionResult]:
    return [
        created_permission(record=record, user=user, resources=resources)
        for user, resources in zip(
            spec.users, resources_of_users(naming=resource_naming, spec=spec, keys=keys), strict=True
        )
    ]


def created_permission(
    *, record: SagaRecord, user: DatabaseUserSpec, resources: UserResources
) -> DatabasePermissionResult:
    created_user: CreatedResource = created_resource(record=record, step_key=resources.user.step_key)
    created_acl: CreatedResource = created_resource(record=record, step_key=resources.acl.step_key)
    created_role: CreatedResource = created_resource(record=record, step_key=resources.role.step_key)
    return DatabasePermissionResult(
        user_uid=created_user.uid,
        user_name=created_user.name,
        user_password=user.password,
        acl_uid=created_acl.uid,
        acl_rule=NewAcl.model_validate(obj=created_acl.fields).acl,
        role_uid=created_role.uid,
        role_name=created_role.name,
    )


def created_active_active_result(
    *,
    sites: Sites,
    spec: ActiveActiveSpec,
    record: SagaRecord,
    resource_naming: UserResourceNaming,
) -> ActiveActiveDatabaseResult:
    crdb: CrdbConfigSnapshot = CrdbConfigSnapshot.model_validate(
        obj=record.step(key=READ_CRDB_STEP_KEY).result
    )
    databases: list[dict[str, JsonValue]] = [
        database_read_on(keys=site.keys, record=record) for site in sites.members
    ]
    return ActiveActiveDatabaseResult.model_validate(
        obj={
            "kind": DatabaseKind.ACTIVE_ACTIVE,
            "name": databases[0][NAME_FIELD],
            "memory_size": databases[0][MEMORY_SIZE_FIELD],
            "crdb": crdb_result(guid=created_crdb_guid(record=record), crdb=crdb),
            "clusters": [
                active_active_cluster_result(
                    cluster=site.cluster,
                    instances=crdb.instances,
                    cluster_result=database_cluster_result(
                        cluster=site.cluster,
                        database=database,
                        permissions=created_permissions(
                            record=record, spec=spec, resource_naming=resource_naming, keys=site.keys
                        ),
                    ),
                )
                for site, database in zip(sites.members, databases, strict=True)
            ],
        }
    )


def database_read_on(*, keys: SiteKeys, record: SagaRecord) -> dict[str, JsonValue]:
    read_step_key: str = keys.of(step_key=READ_DATABASE_STEP_KEY)
    return DatabaseFieldsSnapshot.model_validate(obj=record.step(key=read_step_key).result).values


def created_crdb_guid(*, record: SagaRecord) -> str:
    return CreatedCrdb.model_validate(obj=record.step(key=CRDB_STEP_KEY).result).guid


def created_crdb_guid_or_none(*, record: SagaRecord) -> UUID | None:
    crdb_step: StepRecord | None = record.find_step(key=CRDB_STEP_KEY)
    if crdb_step is None:
        return None
    try:
        guid: str = CreatedCrdb.model_validate(obj=crdb_step.result).guid
    except ValidationError:
        return None
    try:
        return UUID(guid)
    except ValueError:
        logger.warning(msg=f"step {CRDB_STEP_KEY} holds {guid!r}, which is not a CRDB guid")
        return None


def succeeded_creation(*, trace_id: str, database: DatabaseResult | ActiveActiveDatabaseResult) -> Operation:
    return Operation(trace_id=trace_id, status=OperationStatus.SUCCEEDED, database=database)
