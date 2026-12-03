from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.consts.cluster_api import ROLES_PERMISSIONS_FIELD
from redis_enterprise_services.planning.step_inputs import uid_created_by_step
from redis_enterprise_services.planning.user_resources import UserResources
from redis_enterprise_services.saga.plan.step_results import StepResults


class RolePermission(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    role_uid: int
    redis_acl_uid: int


def roles_permissions_values(*, role_permissions: list[RolePermission]) -> dict[str, JsonValue]:
    return {ROLES_PERMISSIONS_FIELD: [permission.model_dump(mode="json") for permission in role_permissions]}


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
