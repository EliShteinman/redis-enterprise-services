import logging
from functools import partial

from redis_enterprise_services.dtos.steps.crdb_instances_snapshot import CrdbInstancesSnapshot
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.creation.active_active_steps import ActiveActiveSteps
from redis_enterprise_services.planning.keys import (
    PERMISSIONS_STEP_KEY,
    crdb_task_id,
    lock_keys,
    locked_user_names,
)
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.planning.site import Sites
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.update.permissions_steps import (
    PermissionSource,
    crdb_role_permissions_input,
)
from redis_enterprise_services.planning.update.single_site_permissions_planner import (
    SingleSitePermissionsPlanner,
    SitePermissions,
    SiteUpdate,
    site_update,
)
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep, SagaPlan
from redis_enterprise_services.steps.crdb.update_crdb_instances import UpdateCrdbInstancesInput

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

    def plan(self, *, saga_id: str, sites: Sites, tree: CrdbTree, users: list[DesiredUser]) -> SagaPlan:
        updates: list[SiteUpdate] = site_updates(sites=sites, tree=tree, users=users)
        planned: list[SitePermissions] = [
            self._site_planner.site_permissions(update=update) for update in updates
        ]
        steps: list[AnyPlannedStep] = self._steps_in_order(
            sites=sites,
            tree=tree,
            planned=planned,
            role_permissions=self._role_permissions_steps(
                saga_id=saga_id,
                sites=sites,
                tree=tree,
                sources_by_instance=changed_sources_by_instance(tree=tree, updates=updates, planned=planned),
            ),
        )
        logger.info(msg=f"updating the permissions of Active-Active {tree.name} plans {len(steps)} steps")
        return SagaPlan(
            steps=steps,
            lock_keys=permissions_lock_keys(
                sites=sites, database_name=tree.name, updates=updates, users=users
            ),
        )

    def _steps_in_order(
        self,
        *,
        sites: Sites,
        tree: CrdbTree,
        planned: list[SitePermissions],
        role_permissions: list[AnyPlannedStep],
    ) -> list[AnyPlannedStep]:
        return [
            *(step for site in planned for step in site.creations),
            *(step for site in planned for step in site.acl_updates),
            *role_permissions,
            *(step for site in planned for step in site.reads),
            self._active_active_steps.existing_crdb_read_step(
                coordinator=sites.coordinator.address, guid=tree.crdb_guid
            ),
            *(step for site in planned for step in site.passwords),
            *(step for site in planned for step in site.removals),
        ]

    def role_permissions_change(
        self, *, coordinator: ConfiguredCluster, tree: CrdbTree, updates: list[SiteUpdate]
    ) -> list[PlannedResource]:
        if not any(update.diff.changes_the_role_permissions for update in updates):
            return []
        return [
            PlannedResource(
                step_key=PERMISSIONS_STEP_KEY,
                cluster_url=coordinator.api_url,
                resource_type=ClusterResourceKind.PERMISSIONS,
                name=tree.name,
                crdb_guid=tree.crdb_guid,
            )
        ]

    def _role_permissions_steps(
        self,
        *,
        saga_id: str,
        sites: Sites,
        tree: CrdbTree,
        sources_by_instance: dict[int, list[PermissionSource]],
    ) -> list[AnyPlannedStep]:
        if not sources_by_instance:
            return []
        build_input: partial[UpdateCrdbInstancesInput] = partial(
            crdb_role_permissions_input,
            coordinator=sites.coordinator.address,
            guid=str(tree.crdb_guid),
            sources_by_instance=sources_by_instance,
            task_id=crdb_task_id(saga_id=saga_id, step_key=PERMISSIONS_STEP_KEY),
        )
        update: SagaStep[UpdateCrdbInstancesInput, CrdbInstancesSnapshot] = (
            self._active_active_steps.update_instances
        )
        return [PlannedStep(key=PERMISSIONS_STEP_KEY, step=update, build_input=build_input)]


def permissions_lock_keys(
    *, sites: Sites, database_name: str, updates: list[SiteUpdate], users: list[DesiredUser]
) -> list[str]:
    return lock_keys(
        clusters=sites.clusters,
        database_name=database_name,
        user_names=locked_user_names(
            trees=[update.tree for update in updates], user_names=[user.name for user in users]
        ),
    )


def changed_sources_by_instance(
    *, tree: CrdbTree, updates: list[SiteUpdate], planned: list[SitePermissions]
) -> dict[int, list[PermissionSource]]:
    return {
        site_tree.instance_id: permissions.sources
        for site_tree, update, permissions in zip(tree.sites, updates, planned, strict=True)
        if update.diff.changes_the_role_permissions
    }


def site_updates(*, sites: Sites, tree: CrdbTree, users: list[DesiredUser]) -> list[SiteUpdate]:
    return [
        site_update(site=placed.site, tree=placed.tree.database_tree(name=tree.name), users=users)
        for placed in sites.placed(trees=tree.sites)
    ]
