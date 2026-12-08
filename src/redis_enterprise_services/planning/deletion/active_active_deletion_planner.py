import logging
from functools import partial

from redis_enterprise_services.planning.deletion.single_site_deletion_planner import SingleSiteDeletionPlanner
from redis_enterprise_services.planning.keys import DELETE_CRDB_STEP_KEY, crdb_task_id, lock_keys
from redis_enterprise_services.planning.planned_resource import PlannedDeletion
from redis_enterprise_services.planning.site import Sites
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.step_inputs import fixed_input
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep, SagaPlan
from redis_enterprise_services.steps.crdb.delete_crdb import DeleteCrdbInput, DeletedCrdb
from redis_enterprise_services.steps.crdb.local_database import LocalDatabase

logger: logging.Logger = logging.getLogger(name=__name__)


class ActiveActiveDeletionPlanner:
    def __init__(
        self,
        *,
        delete_crdb: SagaStep[DeleteCrdbInput, DeletedCrdb],
        site_planner: SingleSiteDeletionPlanner,
    ) -> None:
        self._delete_crdb: SagaStep[DeleteCrdbInput, DeletedCrdb] = delete_crdb
        self._site_planner: SingleSiteDeletionPlanner = site_planner

    def plan(self, *, saga_id: str, sites: Sites, tree: CrdbTree) -> SagaPlan:
        children: list[PlannedDeletion] = self.child_deletions(sites=sites, tree=tree)
        logger.info(msg=f"deleting Active-Active {tree.name} plans the CRDB and {len(children)} more steps")
        return SagaPlan(
            steps=[
                self._crdb_step(saga_id=saga_id, sites=sites, tree=tree),
                *(self._site_planner.planned_step(planned=planned) for planned in children),
            ],
            lock_keys=lock_keys(
                clusters=sites.clusters,
                database_name=tree.name,
                user_names=distinct_user_names(tree=tree),
            ),
        )

    def _crdb_step(self, *, saga_id: str, sites: Sites, tree: CrdbTree) -> AnyPlannedStep:
        return PlannedStep(
            key=DELETE_CRDB_STEP_KEY,
            step=self._delete_crdb,
            build_input=partial(
                fixed_input, step_input=self.crdb_deletion(saga_id=saga_id, sites=sites, tree=tree)
            ),
        )

    def crdb_deletion(self, *, saga_id: str, sites: Sites, tree: CrdbTree) -> DeleteCrdbInput:
        return DeleteCrdbInput(
            coordinator=sites.coordinator.address,
            guid=str(tree.crdb_guid),
            name=tree.name,
            task_id=crdb_task_id(saga_id=saga_id, step_key=DELETE_CRDB_STEP_KEY),
            local_databases=[
                LocalDatabase(cluster=site.address, db_uid=site_tree.db_uid)
                for site, site_tree in sites.placed(trees=tree.sites)
            ],
        )

    def child_deletions(self, *, sites: Sites, tree: CrdbTree) -> list[PlannedDeletion]:
        return [
            planned
            for site, site_tree in sites.placed(trees=tree.sites)
            for planned in self._site_planner.user_deletions(
                site=site, tree=site_tree.database_tree(name=tree.name)
            )
        ]


def distinct_user_names(*, tree: CrdbTree) -> list[str]:
    return list(dict.fromkeys(user.user_name for site_tree in tree.sites for user in site_tree.permissions))
