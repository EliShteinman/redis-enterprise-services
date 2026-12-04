import logging
from functools import partial

from redis_enterprise_services.dtos.steps.removed_instance import RemovedInstance
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.creation.active_active_steps import ActiveActiveSteps
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import SingleSiteDeletionPlanner
from redis_enterprise_services.planning.keys import (
    REMOVE_INSTANCE_STEP_KEY,
    crdb_task_id,
    lock_keys,
    locked_user_names,
)
from redis_enterprise_services.planning.planned_resource import (
    PlannedDeletion,
    PlannedResource,
    planned_resources_of,
)
from redis_enterprise_services.planning.site import PlacedSite, Site
from redis_enterprise_services.planning.site_change.site_reads import unchanged_site_reads
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.step_inputs import fixed_input
from redis_enterprise_services.planning.update.permissions_steps import PermissionsSteps
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep, SagaPlan
from redis_enterprise_services.steps.crdb.local_database import LocalDatabase
from redis_enterprise_services.steps.crdb.remove_crdb_instance import RemoveCrdbInstanceInput

logger: logging.Logger = logging.getLogger(name=__name__)


class SiteRemovalPlanner:
    def __init__(
        self,
        *,
        remove_instance: SagaStep[RemoveCrdbInstanceInput, RemovedInstance],
        creation_steps: CreationSteps,
        active_active_steps: ActiveActiveSteps,
        permissions_steps: PermissionsSteps,
        deletion_planner: SingleSiteDeletionPlanner,
    ) -> None:
        self._remove_instance: SagaStep[RemoveCrdbInstanceInput, RemovedInstance] = remove_instance
        self._creation_steps: CreationSteps = creation_steps
        self._active_active_steps: ActiveActiveSteps = active_active_steps
        self._permissions_steps: PermissionsSteps = permissions_steps
        self._deletion_planner: SingleSiteDeletionPlanner = deletion_planner

    def plan(
        self, *, saga_id: str, remaining: list[PlacedSite], leaving: PlacedSite, tree: CrdbTree
    ) -> SagaPlan:
        coordinator, _ = remaining[0]
        leaving_site, _ = leaving
        steps: list[AnyPlannedStep] = [
            *(
                step
                for placed in remaining
                for step in unchanged_site_reads(
                    placed=placed,
                    creation_steps=self._creation_steps,
                    permissions_steps=self._permissions_steps,
                )
            ),
            self._active_active_steps.existing_crdb_read_step(
                coordinator=coordinator.address, guid=tree.crdb_guid
            ),
            self._remove_instance_step(saga_id=saga_id, coordinator=coordinator, leaving=leaving, tree=tree),
            *(
                self._deletion_planner.planned_step(planned=planned)
                for planned in self.user_deletions(leaving=leaving, tree=tree)
            ),
        ]
        logger.info(
            msg=f"removing {leaving_site.cluster.fqdn} from Active-Active {tree.name} plans "
            f"{len(steps)} steps"
        )
        return SagaPlan(
            steps=steps,
            lock_keys=lock_keys(
                clusters=[*(site.cluster for site, _ in remaining), leaving_site.cluster],
                database_name=tree.name,
                user_names=locked_user_names(
                    trees=[site_tree.database_tree(name=tree.name) for site_tree in tree.sites], user_names=[]
                ),
            ),
        )

    def user_deletions(self, *, leaving: PlacedSite, tree: CrdbTree) -> list[PlannedDeletion]:
        site, site_tree = leaving
        return self._deletion_planner.user_deletions(site=site, tree=site_tree.database_tree(name=tree.name))

    def planned_resources(self, *, leaving: PlacedSite, tree: CrdbTree) -> list[PlannedResource]:
        site, site_tree = leaving
        return [
            PlannedResource(
                step_key=REMOVE_INSTANCE_STEP_KEY,
                cluster_url=site.cluster.api_url,
                resource_type=ClusterResourceKind.DATABASE,
                name=tree.name,
                uid=site_tree.db_uid,
                crdb_guid=tree.crdb_guid,
            ),
            *planned_resources_of(deletions=self.user_deletions(leaving=leaving, tree=tree)),
        ]

    def _remove_instance_step(
        self, *, saga_id: str, coordinator: Site, leaving: PlacedSite, tree: CrdbTree
    ) -> AnyPlannedStep:
        site, site_tree = leaving
        return PlannedStep(
            key=REMOVE_INSTANCE_STEP_KEY,
            step=self._remove_instance,
            build_input=partial(
                fixed_input,
                step_input=RemoveCrdbInstanceInput(
                    coordinator=coordinator.address,
                    guid=str(tree.crdb_guid),
                    instance_id=site_tree.instance_id,
                    local_database=LocalDatabase(cluster=site.address, db_uid=site_tree.db_uid),
                    task_id=crdb_task_id(saga_id=saga_id, step_key=REMOVE_INSTANCE_STEP_KEY),
                ),
            ),
        )
