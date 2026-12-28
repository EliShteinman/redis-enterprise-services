import logging
from functools import partial

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.creation.active_active_steps import ActiveActiveSteps
from redis_enterprise_services.planning.keys import (
    PERMISSIONS_STEP_KEY,
    crdb_task_id,
    lock_keys,
)
from redis_enterprise_services.planning.site import PlacedSite
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.update.permissions_steps import (
    PermissionSource,
    crdb_role_permissions_input,
)
from redis_enterprise_services.planning.update.planned_change import PlannedChange
from redis_enterprise_services.planning.update.single_site_permissions_planner import (
    SingleSitePermissionsPlanner,
    SitePermissions,
    SiteUpdate,
    locked_user_names,
    site_update,
)
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep, SagaPlan

logger: logging.Logger = logging.getLogger(name=__name__)


class ActiveActivePermissionsPlanner:
    def __init__(
        self,
        *,
        site_planner: SingleSitePermissionsPlanner,
        active_active_steps: ActiveActiveSteps,
    ) -> None:
        self._site_planner: SingleSitePermissionsPlanner = site_planner
        self._active_active_steps: ActiveActiveSteps = active_active_steps

    def plan(
        self, *, saga_id: str, sites: list[PlacedSite], tree: CrdbTree, users: list[DesiredUser]
    ) -> SagaPlan:
        updates: list[SiteUpdate] = site_updates(sites=sites, tree=tree, users=users)
        planned: list[SitePermissions] = [
            self._site_planner.site_permissions(update=update) for update in updates
        ]
        coordinator: ClusterAddress = sites[0].site.address
        role_permissions: list[AnyPlannedStep] = self._role_permissions_steps(
            saga_id=saga_id,
            coordinator=coordinator,
            guid=str(tree.crdb_guid),
            sources_by_instance=changed_sources_by_instance(sites=sites, updates=updates, planned=planned),
        )
        steps: list[AnyPlannedStep] = self._steps_in_order(
            coordinator=coordinator, tree=tree, planned=planned, role_permissions=role_permissions
        )
        logger.info(msg=f"updating the permissions of Active-Active {tree.name} plans {len(steps)} steps")
        keys: list[str] = permissions_lock_keys(sites=sites, tree=tree, users=users)
        return SagaPlan(steps=steps, lock_keys=keys)

    def _steps_in_order(
        self,
        *,
        coordinator: ClusterAddress,
        tree: CrdbTree,
        planned: list[SitePermissions],
        role_permissions: list[AnyPlannedStep],
    ) -> list[AnyPlannedStep]:
        return [
            *(step for site in planned for step in site.creations),
            *(step for site in planned for step in site.acl_updates),
            *role_permissions,
            *(step for site in planned for step in site.reads),
            self._active_active_steps.existing_crdb_read_step(coordinator=coordinator, guid=tree.crdb_guid),
            *(step for site in planned for step in site.passwords),
            *(step for site in planned for step in site.removals),
        ]

    def role_permissions_change(
        self, *, coordinator: ConfiguredCluster, tree: CrdbTree, updates: list[SiteUpdate]
    ) -> list[PlannedChange]:
        if not any(update.diff.changes_the_role_permissions for update in updates):
            return []
        return [
            PlannedChange(
                step_key=PERMISSIONS_STEP_KEY,
                cluster=coordinator,
                resource_type=ClusterResourceKind.PERMISSIONS,
                name=tree.name,
                uid=None,
                crdb_guid=tree.crdb_guid,
            )
        ]

    def _role_permissions_steps(
        self,
        *,
        saga_id: str,
        coordinator: ClusterAddress,
        guid: str,
        sources_by_instance: dict[int, list[PermissionSource]],
    ) -> list[AnyPlannedStep]:
        if not sources_by_instance:
            return []
        return [
            PlannedStep(
                key=PERMISSIONS_STEP_KEY,
                step=self._active_active_steps.update_instances,
                build_input=partial(
                    crdb_role_permissions_input,
                    coordinator=coordinator,
                    guid=guid,
                    sources_by_instance=sources_by_instance,
                    task_id=crdb_task_id(saga_id=saga_id, step_key=PERMISSIONS_STEP_KEY),
                ),
            )
        ]


def permissions_lock_keys(*, sites: list[PlacedSite], tree: CrdbTree, users: list[DesiredUser]) -> list[str]:
    return lock_keys(
        clusters=[placed.site.cluster for placed in sites],
        database_name=tree.name,
        user_names=locked_user_names(
            trees=[placed.tree.database_tree(name=tree.name) for placed in sites], users=users
        ),
    )


def changed_sources_by_instance(
    *, sites: list[PlacedSite], updates: list[SiteUpdate], planned: list[SitePermissions]
) -> dict[int, list[PermissionSource]]:
    return {
        placed.tree.instance_id: permissions.sources
        for placed, update, permissions in zip(sites, updates, planned, strict=True)
        if update.diff.changes_the_role_permissions
    }


def site_updates(*, sites: list[PlacedSite], tree: CrdbTree, users: list[DesiredUser]) -> list[SiteUpdate]:
    return [
        site_update(
            site=placed.site,
            tree=placed.tree.database_tree(name=tree.name),
            users=users,
        )
        for placed in sites
    ]
