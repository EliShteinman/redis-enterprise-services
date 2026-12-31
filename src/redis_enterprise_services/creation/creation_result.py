from pydantic import ValidationError

from redis_enterprise_services.creation.created_crdb_guid import created_crdb_guid_or_none
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.dtos.cluster.stored_objects import StoredAcl
from redis_enterprise_services.dtos.cluster.whole_database import WholeDatabase
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.models.stored_database_settings import StoredDatabaseSettings
from redis_enterprise_services.operations.errors.public_errors import public_code_of
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.active_active_database_result import (
    AnyDatabaseResult,
)
from redis_enterprise_services.operations.results.database_result import (
    ClusterDatabaseResult,
    DatabaseAccessResult,
    DatabaseClusterResult,
    DatabaseEndpointResult,
    DatabasePermissionResult,
    DatabaseResult,
)
from redis_enterprise_services.planning.keys import (
    READ_DATABASE_STEP_KEY,
)
from redis_enterprise_services.planning.planned import (
    PlannedResource,
    UserResourceNaming,
    UserResources,
    resources_of_users,
)
from redis_enterprise_services.planning.site import SINGLE_SITE_KEYS, SiteKeys
from redis_enterprise_services.planning.spec.database_spec import (
    DatabaseSpec,
    DatabaseUserSpec,
)
from redis_enterprise_services.resources.models import NewAcl
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepError, StepRecord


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


def database_result(
    *,
    cluster: ConfiguredCluster,
    database_fields: DatabaseFields,
    permissions: list[DatabasePermissionResult],
) -> DatabaseResult:
    read_database: WholeDatabase = whole_database(fields=database_fields)
    return DatabaseResult(
        kind="single_site",
        name=read_database.name,
        memory_size=read_database.memory_size,
        cluster=database_cluster_result(
            cluster=cluster,
            read_database=read_database,
            permissions=permissions,
        ),
    )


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


def whole_database(*, fields: DatabaseFields) -> WholeDatabase:
    return WholeDatabase.model_validate(obj=fields.model_dump())


def database_cluster_result(
    *,
    cluster: ConfiguredCluster,
    read_database: WholeDatabase,
    permissions: list[DatabasePermissionResult],
) -> DatabaseClusterResult:
    return DatabaseClusterResult(
        cluster=cluster.fqdn,
        cluster_url=cluster.api_url,
        network=cluster.network,
        site=cluster.site,
        environment=cluster.environment,
        access=database_access(database=read_database),
        db=ClusterDatabaseResult(
            db_uid=read_database.uid,
            settings=stored_settings(database=read_database),
            permissions=permissions,
        ),
    )


def database_access(*, database: WholeDatabase) -> DatabaseAccessResult:
    return DatabaseAccessResult(
        endpoints=[
            DatabaseEndpointResult(dns_name=endpoint.dns_name, port=endpoint.port, addr=endpoint.addr)
            for endpoint in database.endpoints
        ]
    )


def stored_settings(*, database: WholeDatabase) -> StoredDatabaseSettings:
    return StoredDatabaseSettings.model_validate(obj=database.model_dump())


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


def created_resource(*, record: SagaRecord, step_key: str) -> CreatedResource:
    return record.result_of(key=step_key, result_type=CreatedResource)


def acl_rule_of(*, created_acl: CreatedResource[StoredAcl]) -> str:
    return NewAcl.model_validate(obj=created_acl.fields.model_dump()).acl


def created_uid_or_none(*, record: SagaRecord, step_key: str) -> int | None:
    try:
        return created_resource(record=record, step_key=step_key).uid
    except ValidationError:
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


def public_code_and_message(*, error: StepError | None) -> str | None:
    return f"{public_code_of(internal_code=error.code)}: {error.message}" if error else None
