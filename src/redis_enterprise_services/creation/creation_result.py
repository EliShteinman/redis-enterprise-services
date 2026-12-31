from redis_enterprise_services.commands.database_results import (
    created_resource,
    database_read,
    database_result,
)
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource
from redis_enterprise_services.dtos.cluster.stored_objects import StoredAcl
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.results.active_active_database_result import (
    AnyDatabaseResult,
)
from redis_enterprise_services.operations.results.database_result import (
    DatabasePermissionResult,
    DatabaseResult,
)
from redis_enterprise_services.planning.site import Site, SiteKeys
from redis_enterprise_services.planning.spec.database_spec import (
    DatabaseSpec,
    DatabaseUserSpec,
)
from redis_enterprise_services.planning.user_resources import (
    UserResourceNaming,
    UserResources,
    resources_of_users,
)
from redis_enterprise_services.resources.models import NewAcl
from redis_enterprise_services.saga.contract.saga_record import SagaRecord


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


def succeeded_creation(*, trace_id: str, database: AnyDatabaseResult) -> Operation:
    return Operation(trace_id=trace_id, status=OperationStatus.SUCCEEDED, database=database)
