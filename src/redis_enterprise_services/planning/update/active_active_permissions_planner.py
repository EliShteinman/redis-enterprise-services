import logging
from functools import partial

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.config.service.state_settings import LockKeyTemplates
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.creation.active_active_steps import ActiveActiveSteps
from redis_enterprise_services.planning.creation.creation_steps import fixed_input
from redis_enterprise_services.planning.keys import (
    PERMISSIONS_STEP_KEY,
    READ_CRDB_STEP_KEY,
    crdb_task_id,
    lock_keys,
    on_site,
)
from redis_enterprise_services.planning.placement import address_of, coordinator_of
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.update.permissions_steps import (
    AnyPlannedStep,
    PermissionSource,
    PermissionsSteps,
)
from redis_enterprise_services.planning.update.single_site_permissions_planner import (
    SingleSitePermissionsPlanner,
    SitePermissions,
    SiteUpdate,
    locked_user_names,
    site_update,
)
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.steps.crdb.read_crdb import ReadCrdbInput

logger: logging.Logger = logging.getLogger(name=__name__)

type PlacedSite = tuple[ConfiguredCluster, SiteTree]


class ActiveActivePermissionsPlanner:
    def __init__(
        self,
        *,
        site_planner: SingleSitePermissionsPlanner,
        permissions_steps: PermissionsSteps,
        active_active_steps: ActiveActiveSteps,
        lock_key_templates: LockKeyTemplates,
    ) -> None:
        self._site_planner: SingleSitePermissionsPlanner = site_planner
        self._permissions_steps: PermissionsSteps = permissions_steps
        self._active_active_steps: ActiveActiveSteps = active_active_steps
        self._lock_key_templates: LockKeyTemplates = lock_key_templates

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
            *self._pairs_steps(
                saga_id=saga_id,
                coordinator=coordinator,
                tree=tree,
                sites=sites,
                updates=updates,
                planned=planned,
            ),
            *(step for site in planned for step in site.reads),
            self._read_crdb_step(coordinator=coordinator, tree=tree),
            *(step for site in planned for step in site.passwords),
            *(step for site in planned for step in site.removals),
        ]
        logger.info(msg=f"updating the permissions of Active-Active {tree.name} plans {len(steps)} steps")
        return SagaPlan(
            steps=steps,
            lock_keys=lock_keys(
                templates=self._lock_key_templates,
                clusters=[cluster for cluster, _ in sites],
                database_name=tree.name,
                user_names=locked_user_names(
                    trees=[site.database_tree(name=tree.name) for _, site in sites], users=users
                ),
            ),
        )

    def _pairs_steps(
        self,
        *,
        saga_id: str,
        coordinator: ClusterAddress,
        tree: CrdbTree,
        sites: list[PlacedSite],
        updates: list[SiteUpdate],
        planned: list[SitePermissions],
    ) -> list[AnyPlannedStep]:
        sources_by_instance: dict[int, list[PermissionSource]] = {
            site.instance_id: permissions.sources
            for (_, site), update, permissions in zip(sites, updates, planned, strict=True)
            if update.diff.changes_the_pairs()
        }
        if not sources_by_instance:
            return []
        return [
            PlannedStep(
                key=PERMISSIONS_STEP_KEY,
                step=self._active_active_steps.update_instances,
                build_input=partial(
                    self._permissions_steps.crdb_pairs_input,
                    coordinator=coordinator,
                    guid=str(tree.crdb_guid),
                    sources_by_instance=sources_by_instance,
                    task_id=crdb_task_id(saga_id=saga_id, step_key=PERMISSIONS_STEP_KEY),
                ),
            )
        ]

    def _read_crdb_step(self, *, coordinator: ClusterAddress, tree: CrdbTree) -> AnyPlannedStep:
        return PlannedStep(
            key=READ_CRDB_STEP_KEY,
            step=self._active_active_steps.read_crdb,
            build_input=partial(
                fixed_input, step_input=ReadCrdbInput(coordinator=coordinator, guid=str(tree.crdb_guid))
            ),
        )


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
