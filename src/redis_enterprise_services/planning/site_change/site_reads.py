from functools import partial

from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.keys import READ_DATABASE_STEP_KEY, READ_PERMISSIONS_STEP_KEY
from redis_enterprise_services.planning.site import PlacedSite
from redis_enterprise_services.planning.spec.database_tree import SiteTree
from redis_enterprise_services.planning.update.permissions.permission_sources import (
    HeldPermission,
    PermissionSource,
)
from redis_enterprise_services.planning.update.permissions.permissions_steps import (
    PermissionsSteps,
    read_database_input,
)
from redis_enterprise_services.resources.held_permission import WantedPermission
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep


def unchanged_sites_reads(
    *, sites: list[PlacedSite], creation_steps: CreationSteps, permissions_steps: PermissionsSteps
) -> list[AnyPlannedStep]:
    return [
        step
        for placed in sites
        for step in unchanged_site_reads(
            placed=placed, creation_steps=creation_steps, permissions_steps=permissions_steps
        )
    ]


def unchanged_site_reads(
    *, placed: PlacedSite, creation_steps: CreationSteps, permissions_steps: PermissionsSteps
) -> list[AnyPlannedStep]:
    sources: list[PermissionSource] = held_permissions(tree=placed.tree)
    return [
        unchanged_database_read(placed=placed, creation_steps=creation_steps, sources=sources),
        permissions_steps.read_permissions_step(
            key=placed.site.keys.of(step_key=READ_PERMISSIONS_STEP_KEY),
            address=placed.site.address,
            sources=sources,
        ),
    ]


def held_permissions(*, tree: SiteTree) -> list[PermissionSource]:
    return [
        HeldPermission(
            permission=WantedPermission(
                user_uid=user.user_uid, role_uid=user.role_uid, acl_uid=user.acl_uid, acl_rule=None
            )
        )
        for user in tree.permissions
    ]


def unchanged_database_read(
    *, placed: PlacedSite, creation_steps: CreationSteps, sources: list[PermissionSource]
) -> AnyPlannedStep:
    return PlannedStep(
        key=placed.site.keys.of(step_key=READ_DATABASE_STEP_KEY),
        step=creation_steps.read_database,
        build_input=partial(
            read_database_input,
            address=placed.site.address,
            database_uid=placed.tree.db_uid,
            sources=sources,
            role_permissions_planned=False,
        ),
    )
