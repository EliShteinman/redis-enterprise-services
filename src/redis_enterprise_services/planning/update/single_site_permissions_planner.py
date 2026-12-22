import logging
from functools import partial
from typing import ClassVar, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import SingleSiteDeletionPlanner
from redis_enterprise_services.planning.keys import (
    PERMISSIONS_STEP_KEY,
    READ_DATABASE_STEP_KEY,
    READ_PERMISSIONS_STEP_KEY,
    lock_keys,
    password_step_key,
    update_acl_step_key,
)
from redis_enterprise_services.planning.placement import address_of
from redis_enterprise_services.planning.planned import (
    UserResource,
    UserResourceNaming,
    UserResources,
    user_resources,
)
from redis_enterprise_services.planning.planned_resource import PlannedDeletion
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.update.permissions_steps import (
    AnyPlannedStep,
    CreatedPermission,
    HeldPermission,
    PermissionSource,
    PermissionsSteps,
    read_database_input,
    update_role_permissions_input,
)
from redis_enterprise_services.planning.update.planned_change import PlannedChange
from redis_enterprise_services.planning.update.users_diff import KeptUser, UsersDiff, as_new_user, users_diff
from redis_enterprise_services.resources.held_permission import WantedPermission
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.saga.plan.step_results import StepResults
from redis_enterprise_services.steps.permissions.set_user_password import SetUserPasswordInput
from redis_enterprise_services.steps.permissions.update_acl import UpdateAclInput

logger: logging.Logger = logging.getLogger(name=__name__)


@runtime_checkable
class KeyOf(Protocol):
    def __call__(self, *, step_key: str) -> str: ...


def same_key(*, step_key: str) -> str:
    return step_key


class SiteUpdate(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    cluster: ConfiguredCluster
    address: ClusterAddress
    tree: DatabaseTree
    users: list[DesiredUser]
    diff: UsersDiff
    key_of: KeyOf


def site_update(
    *, cluster: ConfiguredCluster, tree: DatabaseTree, users: list[DesiredUser], key_of: KeyOf
) -> SiteUpdate:
    return SiteUpdate(
        cluster=cluster,
        address=address_of(cluster=cluster),
        tree=tree,
        users=users,
        diff=users_diff(held=tree.permissions, desired=users),
        key_of=key_of,
    )


class SitePermissions(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    creations: list[AnyPlannedStep]
    acl_updates: list[AnyPlannedStep]
    sources: list[PermissionSource]
    reads: list[AnyPlannedStep]
    passwords: list[AnyPlannedStep]
    removals: list[AnyPlannedStep]


class SingleSitePermissionsPlanner:
    def __init__(
        self,
        *,
        resource_naming: UserResourceNaming,
        creation_steps: CreationSteps,
        permissions_steps: PermissionsSteps,
        deletion_planner: SingleSiteDeletionPlanner,
    ) -> None:
        self._resource_naming: UserResourceNaming = resource_naming
        self._creation_steps: CreationSteps = creation_steps
        self._permissions_steps: PermissionsSteps = permissions_steps
        self._deletion_planner: SingleSiteDeletionPlanner = deletion_planner

    def plan(self, *, cluster: ConfiguredCluster, tree: DatabaseTree, users: list[DesiredUser]) -> SagaPlan:
        update: SiteUpdate = site_update(cluster=cluster, tree=tree, users=users, key_of=same_key)
        site: SitePermissions = self.site_permissions(update=update)
        steps: list[AnyPlannedStep] = [
            *site.creations,
            *site.acl_updates,
            *self._role_permissions_steps(update=update, sources=site.sources),
            *site.reads,
            *site.passwords,
            *site.removals,
        ]
        logger.info(msg=f"updating the permissions of {tree.name} on {cluster.fqdn} plans {len(steps)} steps")
        return SagaPlan(
            steps=steps,
            lock_keys=lock_keys(
                clusters=[cluster],
                database_name=tree.name,
                user_names=locked_user_names(trees=[tree], users=users),
            ),
        )

    def site_permissions(self, *, update: SiteUpdate) -> SitePermissions:
        resources_by_name: dict[str, UserResources] = self._added_resources(update=update)
        sources: list[PermissionSource] = permission_sources(
            update=update, resources_by_name=resources_by_name
        )
        return SitePermissions(
            creations=self._creations(update=update, resources_by_name=resources_by_name),
            acl_updates=self._acl_updates(update=update),
            sources=sources,
            reads=self._reads(update=update, sources=sources),
            passwords=self._passwords(update=update),
            removals=self._removal_steps(update=update),
        )

    def reversible_changes(self, *, update: SiteUpdate) -> list[PlannedChange]:
        return [*self._added_user_changes(update=update), *self._kept_acl_changes(update=update)]

    def _added_user_changes(self, *, update: SiteUpdate) -> list[PlannedChange]:
        return [
            PlannedChange(
                step_key=resource.step_key,
                cluster=update.cluster,
                resource_type=resource.kind,
                name=resource.name,
                uid=None,
            )
            for user in update.diff.added
            for resource in self.user_resources(update=update, user_name=user.name).in_creation_order
        ]

    def _kept_acl_changes(self, *, update: SiteUpdate) -> list[PlannedChange]:
        return [
            PlannedChange(
                step_key=update.key_of(step_key=update_acl_step_key(user_name=user.held.user_name)),
                cluster=update.cluster,
                resource_type=ClusterResourceKind.ACL,
                name=self._resource_naming.acl_name(
                    database_name=update.tree.name, user_name=user.held.user_name
                ),
                uid=user.held.acl_uid,
                new_acl_rule=user.desired.acl_rule,
            )
            for user in update.diff.kept
        ]

    def password_changes(self, *, update: SiteUpdate) -> list[PlannedChange]:
        return [
            PlannedChange(
                step_key=update.key_of(step_key=password_step_key(user_name=new.held.user_name)),
                cluster=update.cluster,
                resource_type=ClusterResourceKind.USER,
                name=new.held.user_name,
                uid=new.held.user_uid,
            )
            for new in update.diff.new_passwords
        ]

    def role_permissions_change(self, *, update: SiteUpdate) -> list[PlannedChange]:
        if not update.diff.changes_the_role_permissions:
            return []
        return [
            PlannedChange(
                step_key=PERMISSIONS_STEP_KEY,
                cluster=update.cluster,
                resource_type=ClusterResourceKind.PERMISSIONS,
                name=update.tree.name,
                uid=update.tree.db_uid,
            )
        ]

    def removals(self, *, update: SiteUpdate) -> list[PlannedDeletion]:
        return [
            keyed_deletion(planned=planned, key_of=update.key_of)
            for planned in self._deletion_planner.user_deletions(
                cluster=update.cluster,
                tree=update.tree.model_copy(update={"permissions": update.diff.removed}),
            )
        ]

    def user_resources(self, *, update: SiteUpdate, user_name: str) -> UserResources:
        resources: UserResources = user_resources(
            resource_naming=self._resource_naming, database_name=update.tree.name, user_name=user_name
        )
        return UserResources(
            acl=keyed(resource=resources.acl, key_of=update.key_of),
            role=keyed(resource=resources.role, key_of=update.key_of),
            user=keyed(resource=resources.user, key_of=update.key_of),
        )

    def _creations(
        self, *, update: SiteUpdate, resources_by_name: dict[str, UserResources]
    ) -> list[AnyPlannedStep]:
        return [
            step
            for user in update.diff.added
            for step in self._creation_steps.user_steps(
                address=update.address,
                user=as_new_user(user=user),
                resources=resources_by_name[user.name],
                database_uid_of=partial(fixed_uid, uid=update.tree.db_uid),
            )
        ]

    def _added_resources(self, *, update: SiteUpdate) -> dict[str, UserResources]:
        return {
            user.name: self.user_resources(update=update, user_name=user.name) for user in update.diff.added
        }

    def _acl_updates(self, *, update: SiteUpdate) -> list[AnyPlannedStep]:
        return [self._acl_update(update=update, user=user) for user in update.diff.kept]

    def _removal_steps(self, *, update: SiteUpdate) -> list[AnyPlannedStep]:
        return [
            self._deletion_planner.planned_step(planned=planned) for planned in self.removals(update=update)
        ]

    def _acl_update(self, *, update: SiteUpdate, user: KeptUser) -> AnyPlannedStep:
        return self._permissions_steps.update_acl_step(
            key=update.key_of(step_key=update_acl_step_key(user_name=user.held.user_name)),
            step_input=UpdateAclInput(
                cluster=update.address,
                uid=user.held.acl_uid,
                name=self._resource_naming.acl_name(
                    database_name=update.tree.name, user_name=user.held.user_name
                ),
                acl_rule=user.desired.acl_rule,
            ),
        )

    def _role_permissions_steps(
        self, *, update: SiteUpdate, sources: list[PermissionSource]
    ) -> list[AnyPlannedStep]:
        if not update.diff.changes_the_role_permissions:
            return []
        return [
            PlannedStep(
                key=PERMISSIONS_STEP_KEY,
                step=self._creation_steps.update_database,
                build_input=partial(
                    update_role_permissions_input,
                    address=update.address,
                    database_uid=update.tree.db_uid,
                    sources=sources,
                ),
            )
        ]

    def _reads(self, *, update: SiteUpdate, sources: list[PermissionSource]) -> list[AnyPlannedStep]:
        return [
            PlannedStep(
                key=update.key_of(step_key=READ_DATABASE_STEP_KEY),
                step=self._creation_steps.read_database,
                build_input=partial(
                    read_database_input,
                    address=update.address,
                    database_uid=update.tree.db_uid,
                    sources=sources,
                    role_permissions_planned=update.diff.changes_the_role_permissions,
                ),
            ),
            self._permissions_steps.read_permissions_step(
                key=update.key_of(step_key=READ_PERMISSIONS_STEP_KEY), address=update.address, sources=sources
            ),
        ]

    def _passwords(self, *, update: SiteUpdate) -> list[AnyPlannedStep]:
        return [
            self._permissions_steps.password_step(
                key=update.key_of(step_key=password_step_key(user_name=new.held.user_name)),
                step_input=SetUserPasswordInput(
                    cluster=update.address,
                    uid=new.held.user_uid,
                    name=new.held.user_name,
                    password=new.password,
                ),
            )
            for new in update.diff.new_passwords
        ]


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


def keyed_deletion(*, planned: PlannedDeletion, key_of: KeyOf) -> PlannedDeletion:
    return planned.model_copy(update={"step_key": key_of(step_key=planned.step_key)})


def keyed(*, resource: UserResource, key_of: KeyOf) -> UserResource:
    return resource.model_copy(update={"step_key": key_of(step_key=resource.step_key)})


def fixed_uid(*, step_results: StepResults, uid: int) -> int:
    return uid


def locked_user_names(*, trees: list[DatabaseTree], users: list[DesiredUser]) -> list[str]:
    held_names: list[str] = [user.user_name for tree in trees for user in tree.permissions]
    desired_names: list[str] = [user.name for user in users]
    return list(dict.fromkeys([*held_names, *desired_names]))
