from typing import Protocol

from pydantic import BaseModel

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.enums.cluster import RoleManagement
from redis_enterprise_services.models.role_permission import RolePermission
from redis_enterprise_services.planning.keys import DATABASE_STEP_KEY
from redis_enterprise_services.planning.planned import UserResources
from redis_enterprise_services.planning.spec.database_spec import DatabaseUserSpec
from redis_enterprise_services.resources.models import CreateResourceInput, NewRole, NewUser
from redis_enterprise_services.saga.plan.step_results import StepResults
from redis_enterprise_services.steps.read_database import ReadDatabaseInput
from redis_enterprise_services.steps.update_database import UpdateDatabaseInput


class UidFromStepResults(Protocol):
    def __call__(self, *, step_results: StepResults) -> int: ...


def fixed_input[TInput: BaseModel](*, step_results: StepResults, step_input: TInput) -> TInput:
    return step_input


def uid_created_by_step(*, step_results: StepResults, step_key: str) -> int:
    return step_results.result_of(key=step_key, result_type=CreatedResource).uid


def created_database_uid(*, step_results: StepResults) -> int:
    return uid_created_by_step(step_results=step_results, step_key=DATABASE_STEP_KEY)


def role_input(
    *,
    step_results: StepResults,
    address: ClusterAddress,
    role_name: str,
    management: RoleManagement,
    database_uid_of: UidFromStepResults,
) -> CreateResourceInput[NewRole]:
    return CreateResourceInput(
        cluster=address,
        spec=NewRole(
            name=role_name, management=management, database_uids=[database_uid_of(step_results=step_results)]
        ),
    )


def user_input(
    *, step_results: StepResults, address: ClusterAddress, user: DatabaseUserSpec, role_step_key: str
) -> CreateResourceInput[NewUser]:
    return CreateResourceInput(
        cluster=address,
        spec=NewUser(
            name=user.name,
            password=user.password,
            role_uids=[uid_created_by_step(step_results=step_results, step_key=role_step_key)],
        ),
    )


def permissions_input(
    *,
    step_results: StepResults,
    address: ClusterAddress,
    database_uid_of: UidFromStepResults,
    resources_of_users: list[UserResources],
) -> UpdateDatabaseInput:
    return UpdateDatabaseInput(
        cluster=address,
        uid=database_uid_of(step_results=step_results),
        values=roles_permissions_values(step_results=step_results, resources_of_users=resources_of_users),
    )


def read_database_input(
    *,
    step_results: StepResults,
    address: ClusterAddress,
    database_uid_of: UidFromStepResults,
    resources_of_users: list[UserResources],
) -> ReadDatabaseInput:
    return ReadDatabaseInput(
        cluster=address,
        uid=database_uid_of(step_results=step_results),
        expected_values=expected_permissions(
            step_results=step_results, resources_of_users=resources_of_users
        ),
    )


def expected_permissions(
    *, step_results: StepResults, resources_of_users: list[UserResources]
) -> DatabaseFields:
    if not resources_of_users:
        return DatabaseFields()
    return roles_permissions_values(step_results=step_results, resources_of_users=resources_of_users)


def roles_permissions_values(
    *, step_results: StepResults, resources_of_users: list[UserResources]
) -> DatabaseFields:
    return DatabaseFields(
        roles_permissions=[
            role_permission(step_results=step_results, resources=resources)
            for resources in resources_of_users
        ]
    )


def role_permission(*, step_results: StepResults, resources: UserResources) -> RolePermission:
    return RolePermission(
        role_uid=uid_created_by_step(step_results=step_results, step_key=resources.role.step_key),
        redis_acl_uid=uid_created_by_step(step_results=step_results, step_key=resources.acl.step_key),
    )
