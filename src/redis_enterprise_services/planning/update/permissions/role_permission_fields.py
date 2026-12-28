from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.models.role_permission import RolePermission
from redis_enterprise_services.planning.update.permissions.permission_sources import PermissionSource
from redis_enterprise_services.resources.held_permission import WantedPermission
from redis_enterprise_services.saga.plan.step_results import StepResults


def role_permission_of(*, wanted: WantedPermission) -> RolePermission:
    return RolePermission(role_uid=wanted.role_uid, redis_acl_uid=wanted.acl_uid)


def planned_roles_permissions(
    *, step_results: StepResults, sources: list[PermissionSource]
) -> DatabaseFields:
    return DatabaseFields(
        roles_permissions=[
            role_permission_of(wanted=source.wanted(step_results=step_results)) for source in sources
        ]
    )


def expected_role_permissions(
    *, step_results: StepResults, sources: list[PermissionSource], role_permissions_planned: bool
) -> DatabaseFields:
    if role_permissions_planned or sources:
        return planned_roles_permissions(step_results=step_results, sources=sources)
    return DatabaseFields()
