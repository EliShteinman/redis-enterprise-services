import logging
from functools import partial
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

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
from redis_enterprise_services.planning.site import PlacedSite, Site, Sites
from redis_enterprise_services.planning.site_change.site_reads import unchanged_site_reads
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.step_inputs import fixed_input
from redis_enterprise_services.planning.update.permissions.permissions_steps import PermissionsSteps
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep, SagaPlan
from redis_enterprise_services.steps.crdb.local_database import LocalDatabase
from redis_enterprise_services.steps.crdb.remove_crdb_instance import RemoveCrdbInstanceInput

logger: logging.Logger = logging.getLogger(name=__name__)


class SiteRemoval(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    sites: Sites
    tree: CrdbTree
    leaving_index: int

    @property
    def leaving(self) -> PlacedSite:
        return self.sites.placed(trees=self.tree.sites)[self.leaving_index]

    @property
    def remaining(self) -> list[PlacedSite]:
        placed: list[PlacedSite] = self.sites.placed(trees=self.tree.sites)
        return placed[: self.leaving_index] + placed[self.leaving_index + 1 :]

    @property
    def leaving_site(self) -> Site:
        return self.sites.members[self.leaving_index]

    @property
    def remaining_sites(self) -> list[Site]:
        return [placed.site for placed in self.remaining]

    @property
    def first_remaining_site(self) -> Site:
        return self.remaining_sites[0]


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

    def plan(self, *, saga_id: str, removal: SiteRemoval) -> SagaPlan:
        tree: CrdbTree = removal.tree
        steps: list[AnyPlannedStep] = [
            *self._remaining_sites_reads(remaining=removal.remaining),
            self._active_active_steps.existing_crdb_read_step(
                coordinator=removal.first_remaining_site.address, guid=tree.crdb_guid
            ),
            self._remove_instance_step(saga_id=saga_id, removal=removal),
            *self._user_deletion_steps(removal=removal),
        ]
        logger.info(
            msg=f"removing {removal.leaving_site.cluster.fqdn} from Active-Active {tree.name} plans "
            f"{len(steps)} steps"
        )
        return SagaPlan(steps=steps, lock_keys=removal_lock_keys(removal=removal))

    def user_deletions(self, *, removal: SiteRemoval) -> list[PlannedDeletion]:
        leaving: PlacedSite = removal.leaving
        return self._deletion_planner.user_deletions(
            site=leaving.site, tree=leaving.tree.database_tree(name=removal.tree.name)
        )

    def _user_deletion_steps(self, *, removal: SiteRemoval) -> list[AnyPlannedStep]:
        return [
            self._deletion_planner.planned_step(planned=planned)
            for planned in self.user_deletions(removal=removal)
        ]

    def _remaining_sites_reads(self, *, remaining: list[PlacedSite]) -> list[AnyPlannedStep]:
        return [
            step
            for placed in remaining
            for step in unchanged_site_reads(
                placed=placed,
                creation_steps=self._creation_steps,
                permissions_steps=self._permissions_steps,
            )
        ]

    def planned_resources(self, *, removal: SiteRemoval) -> list[PlannedResource]:
        return [
            removed_instance_resource(removal=removal),
            *planned_resources_of(deletions=self.user_deletions(removal=removal)),
        ]

    def _remove_instance_step(self, *, saga_id: str, removal: SiteRemoval) -> AnyPlannedStep:
        leaving: PlacedSite = removal.leaving
        return PlannedStep(
            key=REMOVE_INSTANCE_STEP_KEY,
            step=self._remove_instance,
            build_input=partial(
                fixed_input,
                step_input=RemoveCrdbInstanceInput(
                    coordinator=removal.first_remaining_site.address,
                    guid=str(removal.tree.crdb_guid),
                    instance_id=leaving.tree.instance_id,
                    local_database=LocalDatabase(cluster=leaving.site.address, db_uid=leaving.tree.db_uid),
                    task_id=crdb_task_id(saga_id=saga_id, step_key=REMOVE_INSTANCE_STEP_KEY),
                ),
            ),
        )


def removed_instance_resource(*, removal: SiteRemoval) -> PlannedResource:
    leaving: PlacedSite = removal.leaving
    return PlannedResource(
        step_key=REMOVE_INSTANCE_STEP_KEY,
        cluster_url=leaving.site.cluster.api_url,
        resource_type=ClusterResourceKind.DATABASE,
        name=removal.tree.name,
        uid=leaving.tree.db_uid,
        crdb_guid=removal.tree.crdb_guid,
    )


def removal_lock_keys(*, removal: SiteRemoval) -> list[str]:
    tree: CrdbTree = removal.tree
    return lock_keys(
        clusters=[*(site.cluster for site in removal.remaining_sites), removal.leaving_site.cluster],
        database_name=tree.name,
        user_names=locked_user_names(
            trees=[site_tree.database_tree(name=tree.name) for site_tree in tree.sites], user_names=[]
        ),
    )
