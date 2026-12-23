from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.models.role_permission import RolePermission
from redis_enterprise_services.planning.step_inputs import uid_created_by_step
from redis_enterprise_services.planning.user_resources import UserResources
from redis_enterprise_services.saga.plan.step_results import StepResults


def created_role_permissions(
    *, step_results: StepResults, resources_of_users: list[UserResources]
) -> list[RolePermission]:
    return [
        RolePermission(
            role_uid=uid_created_by_step(step_results=step_results, step_key=resources.role.step_key),
            redis_acl_uid=uid_created_by_step(step_results=step_results, step_key=resources.acl.step_key),
        )
        for resources in resources_of_users
    ]


def created_permission_fields(
    *, step_results: StepResults, resources_of_users: list[UserResources]
) -> DatabaseFields:
    return DatabaseFields(
        roles_permissions=created_role_permissions(
            step_results=step_results, resources_of_users=resources_of_users
        )
    )
