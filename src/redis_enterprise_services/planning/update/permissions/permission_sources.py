from typing import ClassVar, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.step_inputs import uid_created_by_step
from redis_enterprise_services.planning.update.permissions.site_update import SiteUpdate
from redis_enterprise_services.planning.update.permissions.users_diff import KeptUser, UsersDiff
from redis_enterprise_services.planning.user_resources import UserResources
from redis_enterprise_services.resources.held_permission import WantedPermission
from redis_enterprise_services.saga.plan.step_results import StepResults


def permission_sources(
    *, update: SiteUpdate, resources_by_name: dict[str, UserResources]
) -> list[PermissionSource]:
    return [
        permission_source(user=user, diff=update.diff, resources_by_name=resources_by_name)
        for user in update.users
    ]


def permission_source(
    *, user: DesiredUser, diff: UsersDiff, resources_by_name: dict[str, UserResources]
) -> PermissionSource:
    kept: KeptUser | None = diff.kept_named(name=user.name)
    if not kept:
        return CreatedPermission(resources=resources_by_name[user.name], acl_rule=user.acl_rule)
    return HeldPermission(
        permission=WantedPermission(
            user_uid=kept.held.user_uid,
            role_uid=kept.held.role_uid,
            acl_uid=kept.held.acl_uid,
            acl_rule=user.acl_rule,
        )
    )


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
