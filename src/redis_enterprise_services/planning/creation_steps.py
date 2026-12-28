from functools import partial
from typing import ClassVar, Protocol

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.consts.cluster_api import ROLES_PERMISSIONS_FIELD
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.enums.cluster import RoleManagement
from redis_enterprise_services.planning.keys import DATABASE_STEP_KEY, PERMISSIONS_STEP_KEY
from redis_enterprise_services.planning.planned import UserResources
from redis_enterprise_services.planning.spec.database_spec import DatabaseUserSpec
from redis_enterprise_services.resources.models import CreateResourceInput, NewAcl, NewRole, NewUser
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep
from redis_enterprise_services.saga.plan.step_results import StepResults
from redis_enterprise_services.steps.read_database import ReadDatabaseInput
from redis_enterprise_services.steps.update_database import UpdateDatabaseInput


class UidFromStepResults(Protocol):
    def __call__(self, *, step_results: StepResults) -> int: ...


class RolePermission(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    role_uid: int
    redis_acl_uid: int


class CreationSteps:
    def __init__(
        self,
        *,
        create_database: SagaStep[CreateResourceInput[DatabaseToCreate], CreatedResource],
        create_acl: SagaStep[CreateResourceInput[NewAcl], CreatedResource],
        create_role: SagaStep[CreateResourceInput[NewRole], CreatedResource],
        create_user: SagaStep[CreateResourceInput[NewUser], CreatedResource],
        update_database: SagaStep[UpdateDatabaseInput, DatabaseFieldsSnapshot],
        read_database: SagaStep[ReadDatabaseInput, DatabaseFieldsSnapshot],
        role_management: RoleManagement,
    ) -> None:
        self.create_database: SagaStep[CreateResourceInput[DatabaseToCreate], CreatedResource] = (
            create_database
        )
        self.create_acl: SagaStep[CreateResourceInput[NewAcl], CreatedResource] = create_acl
        self.create_role: SagaStep[CreateResourceInput[NewRole], CreatedResource] = create_role
        self.create_user: SagaStep[CreateResourceInput[NewUser], CreatedResource] = create_user
        self.update_database: SagaStep[UpdateDatabaseInput, DatabaseFieldsSnapshot] = update_database
        self.read_database: SagaStep[ReadDatabaseInput, DatabaseFieldsSnapshot] = read_database
        self.role_management: RoleManagement = role_management

    def database_step(self, *, address: ClusterAddress, database: DatabaseToCreate) -> AnyPlannedStep:
        return PlannedStep(
            key=DATABASE_STEP_KEY,
            step=self.create_database,
            build_input=partial(fixed_input, step_input=CreateResourceInput(cluster=address, spec=database)),
        )

    def user_steps(
        self,
        *,
        address: ClusterAddress,
        user: DatabaseUserSpec,
        resources: UserResources,
        database_uid_of: UidFromStepResults,
    ) -> list[AnyPlannedStep]:
        return [
            self._acl_step(address=address, user=user, resources=resources),
            self._role_step(address=address, resources=resources, database_uid_of=database_uid_of),
            self._user_step(address=address, user=user, resources=resources),
        ]

    def _acl_step(
        self, *, address: ClusterAddress, user: DatabaseUserSpec, resources: UserResources
    ) -> AnyPlannedStep:
        acl_input: CreateResourceInput[NewAcl] = CreateResourceInput(
            cluster=address, spec=NewAcl(name=resources.acl.name, acl=user.acl_rule)
        )
        return PlannedStep(
            key=resources.acl.step_key,
            step=self.create_acl,
            build_input=partial(fixed_input, step_input=acl_input),
        )

    def _role_step(
        self, *, address: ClusterAddress, resources: UserResources, database_uid_of: UidFromStepResults
    ) -> AnyPlannedStep:
        return PlannedStep(
            key=resources.role.step_key,
            step=self.create_role,
            build_input=partial(
                role_input,
                address=address,
                role_name=resources.role.name,
                management=self.role_management,
                database_uid_of=database_uid_of,
            ),
        )

    def _user_step(
        self, *, address: ClusterAddress, user: DatabaseUserSpec, resources: UserResources
    ) -> AnyPlannedStep:
        return PlannedStep(
            key=resources.user.step_key,
            step=self.create_user,
            build_input=partial(
                user_input, address=address, user=user, role_step_key=resources.role.step_key
            ),
        )

    def permissions_steps(
        self,
        *,
        address: ClusterAddress,
        database_uid_of: UidFromStepResults,
        resources_of_users: list[UserResources],
    ) -> list[AnyPlannedStep]:
        if not resources_of_users:
            return []
        return [
            PlannedStep(
                key=PERMISSIONS_STEP_KEY,
                step=self.update_database,
                build_input=partial(
                    permissions_input,
                    address=address,
                    database_uid_of=database_uid_of,
                    resources_of_users=resources_of_users,
                ),
            )
        ]

    def read_database_step(
        self,
        *,
        key: str,
        address: ClusterAddress,
        database_uid_of: UidFromStepResults,
        resources_of_users: list[UserResources],
    ) -> AnyPlannedStep:
        return PlannedStep(
            key=key,
            step=self.read_database,
            build_input=partial(
                read_database_input,
                address=address,
                database_uid_of=database_uid_of,
                resources_of_users=resources_of_users,
            ),
        )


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
) -> dict[str, JsonValue]:
    return (
        roles_permissions_values(step_results=step_results, resources_of_users=resources_of_users)
        if resources_of_users
        else {}
    )


def roles_permissions_values(
    *, step_results: StepResults, resources_of_users: list[UserResources]
) -> dict[str, JsonValue]:
    return {
        ROLES_PERMISSIONS_FIELD: [
            role_permission(step_results=step_results, resources=resources)
            for resources in resources_of_users
        ]
    }


def role_permission(*, step_results: StepResults, resources: UserResources) -> JsonValue:
    return RolePermission(
        role_uid=uid_created_by_step(step_results=step_results, step_key=resources.role.step_key),
        redis_acl_uid=uid_created_by_step(step_results=step_results, step_key=resources.acl.step_key),
    ).model_dump(mode="json")
