from functools import partial
from typing import ClassVar, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.steps.acl_rule_snapshot import AclRuleSnapshot
from redis_enterprise_services.dtos.steps.password_set import PasswordSet
from redis_enterprise_services.dtos.steps.permissions_snapshot import PermissionsSnapshot
from redis_enterprise_services.models.role_permission import RolePermission
from redis_enterprise_services.planning.step_inputs import fixed_input, uid_created_by_step
from redis_enterprise_services.planning.user_resources import UserResources
from redis_enterprise_services.resources.held_permission import WantedPermission
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep
from redis_enterprise_services.saga.plan.step_results import StepResults
from redis_enterprise_services.steps.crdb.update_crdb_instances import UpdateCrdbInstancesInput
from redis_enterprise_services.steps.permissions.read_permissions import ReadPermissionsInput
from redis_enterprise_services.steps.permissions.set_user_password import SetUserPasswordInput
from redis_enterprise_services.steps.permissions.update_acl import UpdateAclInput
from redis_enterprise_services.steps.read_database import ReadDatabaseInput
from redis_enterprise_services.steps.update_database import UpdateDatabaseInput


@runtime_checkable
class PermissionSource(Protocol):
    def wanted(self, *, step_results: StepResults) -> WantedPermission: ...


class HeldPermission(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    permission: WantedPermission

    def wanted(self, *, step_results: StepResults) -> WantedPermission:
        return self.permission


class CreatedPermission(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    resources: UserResources
    acl_rule: str

    def wanted(self, *, step_results: StepResults) -> WantedPermission:
        return WantedPermission(
            user_uid=uid_created_by_step(step_results=step_results, step_key=self.resources.user.step_key),
            role_uid=uid_created_by_step(step_results=step_results, step_key=self.resources.role.step_key),
            acl_uid=uid_created_by_step(step_results=step_results, step_key=self.resources.acl.step_key),
            acl_rule=self.acl_rule,
        )


class PermissionsSteps:
    def __init__(
        self,
        *,
        update_acl: SagaStep[UpdateAclInput, AclRuleSnapshot],
        read_permissions: SagaStep[ReadPermissionsInput, PermissionsSnapshot],
        set_password: SagaStep[SetUserPasswordInput, PasswordSet],
    ) -> None:
        self.update_acl: SagaStep[UpdateAclInput, AclRuleSnapshot] = update_acl
        self.read_permissions: SagaStep[ReadPermissionsInput, PermissionsSnapshot] = read_permissions
        self.set_password: SagaStep[SetUserPasswordInput, PasswordSet] = set_password

    def update_acl_step(self, *, key: str, step_input: UpdateAclInput) -> AnyPlannedStep:
        return PlannedStep(
            key=key, step=self.update_acl, build_input=partial(fixed_input, step_input=step_input)
        )

    def password_step(self, *, key: str, step_input: SetUserPasswordInput) -> AnyPlannedStep:
        return PlannedStep(
            key=key, step=self.set_password, build_input=partial(fixed_input, step_input=step_input)
        )

    def read_permissions_step(
        self, *, key: str, address: ClusterAddress, sources: list[PermissionSource]
    ) -> AnyPlannedStep:
        return PlannedStep(
            key=key,
            step=self.read_permissions,
            build_input=partial(read_permissions_input, address=address, sources=sources),
        )


def read_permissions_input(
    *, step_results: StepResults, address: ClusterAddress, sources: list[PermissionSource]
) -> ReadPermissionsInput:
    return ReadPermissionsInput(
        cluster=address, wanted=[source.wanted(step_results=step_results) for source in sources]
    )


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


def crdb_role_permissions_input(
    *,
    step_results: StepResults,
    coordinator: ClusterAddress,
    guid: str,
    sources_by_instance: dict[int, list[PermissionSource]],
    task_id: str,
) -> UpdateCrdbInstancesInput:
    return UpdateCrdbInstancesInput(
        coordinator=coordinator,
        guid=guid,
        values_by_instance={
            instance_id: planned_roles_permissions(step_results=step_results, sources=sources)
            for instance_id, sources in sources_by_instance.items()
        },
        task_id=task_id,
    )


def update_role_permissions_input(
    *,
    step_results: StepResults,
    address: ClusterAddress,
    database_uid: int,
    sources: list[PermissionSource],
) -> UpdateDatabaseInput:
    return UpdateDatabaseInput(
        cluster=address,
        uid=database_uid,
        values=planned_roles_permissions(step_results=step_results, sources=sources),
    )


def read_database_input(
    *,
    step_results: StepResults,
    address: ClusterAddress,
    database_uid: int,
    sources: list[PermissionSource],
    role_permissions_planned: bool,
) -> ReadDatabaseInput:
    return ReadDatabaseInput(
        cluster=address,
        uid=database_uid,
        expected_values=expected_role_permissions(
            step_results=step_results, sources=sources, role_permissions_planned=role_permissions_planned
        ),
    )


def expected_role_permissions(
    *, step_results: StepResults, sources: list[PermissionSource], role_permissions_planned: bool
) -> DatabaseFields:
    if role_permissions_planned or sources:
        return planned_roles_permissions(step_results=step_results, sources=sources)
    return DatabaseFields()
