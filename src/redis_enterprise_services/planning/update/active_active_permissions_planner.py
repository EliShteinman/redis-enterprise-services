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
    on_site,
)
from redis_enterprise_services.planning.placement import PlacedSite, address_of, coordinator_of
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.update.permissions_steps import (
    AnyPlannedStep,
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
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan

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
        coordinator: ClusterAddress = address_of(
            cluster=coordinator_of(clusters=[cluster for cluster, _ in sites])
        )
        steps: list[AnyPlannedStep] = [
            *(step for site in planned for step in site.creations),
            *(step for site in planned for step in site.acl_updates),
            *self._role_permissions_steps(
                saga_id=saga_id,
                coordinator=coordinator,
                guid=str(tree.crdb_guid),
                sources_by_instance=changed_sources_by_instance(
                    sites=sites, updates=updates, planned=planned
                ),
            ),
            *(step for site in planned for step in site.reads),
            self._active_active_steps.existing_crdb_read_step(coordinator=coordinator, guid=tree.crdb_guid),
            *(step for site in planned for step in site.passwords),
            *(step for site in planned for step in site.removals),
        ]
        logger.info(msg=f"updating the permissions of Active-Active {tree.name} plans {len(steps)} steps")
        return SagaPlan(
            steps=steps,
            lock_keys=lock_keys(
                clusters=[cluster for cluster, _ in sites],
                database_name=tree.name,
                user_names=locked_user_names(
                    trees=[site.database_tree(name=tree.name) for _, site in sites], users=users
                ),
            ),
        )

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


def changed_sources_by_instance(
    *, sites: list[PlacedSite], updates: list[SiteUpdate], planned: list[SitePermissions]
) -> dict[int, list[PermissionSource]]:
    return {
        site.instance_id: permissions.sources
        for (_, site), update, permissions in zip(sites, updates, planned, strict=True)
        if update.diff.changes_the_role_permissions
    }


def site_updates(*, sites: list[PlacedSite], tree: CrdbTree, users: list[DesiredUser]) -> list[SiteUpdate]:
    return [
        site_update(
            cluster=cluster,
            tree=site.database_tree(name=tree.name),
            users=users,
            key_of=partial(on_site, cluster_fqdn=cluster.fqdn),
        )
        for cluster, site in sites
    ]
