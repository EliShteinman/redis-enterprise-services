from typing import Protocol

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.enums.cluster import RoleManagement
from redis_enterprise_services.planning.keys import DATABASE_STEP_KEY
from redis_enterprise_services.planning.role_permissions import created_permission_fields
from redis_enterprise_services.planning.spec.database_spec import DatabaseUserSpec
from redis_enterprise_services.planning.step_inputs import uid_created_by_step
from redis_enterprise_services.planning.user_resources import UserResources
from redis_enterprise_services.resources.models import CreateResourceInput, NewRole, NewUser
from redis_enterprise_services.saga.plan.step_results import StepResults
from redis_enterprise_services.steps.read_database import ReadDatabaseInput
from redis_enterprise_services.steps.update_database import UpdateDatabaseInput


class UidFromStepResults(Protocol):
    def __call__(self, *, step_results: StepResults) -> int: ...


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
        values=created_permission_fields(step_results=step_results, resources_of_users=resources_of_users),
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
    return created_permission_fields(step_results=step_results, resources_of_users=resources_of_users)
