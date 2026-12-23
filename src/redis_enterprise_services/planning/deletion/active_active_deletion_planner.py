import logging
from functools import partial

from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import (
    AnyPlannedStep,
    SingleSiteDeletionPlanner,
)
from redis_enterprise_services.planning.keys import DELETE_CRDB_STEP_KEY, crdb_task_id, lock_keys, on_site
from redis_enterprise_services.planning.placement import address_of, coordinator_of
from redis_enterprise_services.planning.planned_resource import PlannedDeletion
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree
from redis_enterprise_services.planning.step_inputs import fixed_input
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.steps.crdb.delete_crdb import DeleteCrdbInput, DeletedCrdb, LocalDatabase

logger: logging.Logger = logging.getLogger(name=__name__)

type PlacedSite = tuple[ConfiguredCluster, SiteTree]


class ActiveActiveDeletionPlanner:
    def __init__(
        self,
        *,
        delete_crdb: SagaStep[DeleteCrdbInput, DeletedCrdb],
        site_planner: SingleSiteDeletionPlanner,
    ) -> None:
        self._delete_crdb: SagaStep[DeleteCrdbInput, DeletedCrdb] = delete_crdb
        self._site_planner: SingleSiteDeletionPlanner = site_planner

    def plan(self, *, saga_id: str, sites: list[PlacedSite], tree: CrdbTree) -> SagaPlan:
        children: list[PlannedDeletion] = self.child_deletions(sites=sites, tree=tree)
        logger.info(msg=f"deleting Active-Active {tree.name} plans the CRDB and {len(children)} more steps")
        return SagaPlan(
            steps=[
                self._crdb_step(saga_id=saga_id, sites=sites, tree=tree),
                *(self._site_planner.planned_step(planned=planned) for planned in children),
            ],
            lock_keys=lock_keys(
                clusters=[cluster for cluster, _ in sites],
                database_name=tree.name,
                user_names=distinct_user_names(sites=sites),
            ),
        )

    def _crdb_step(self, *, saga_id: str, sites: list[PlacedSite], tree: CrdbTree) -> AnyPlannedStep:
        return PlannedStep(
            key=DELETE_CRDB_STEP_KEY,
            step=self._delete_crdb,
            build_input=partial(
                fixed_input, step_input=self.crdb_deletion(saga_id=saga_id, sites=sites, tree=tree)
            ),
        )

    def crdb_deletion(self, *, saga_id: str, sites: list[PlacedSite], tree: CrdbTree) -> DeleteCrdbInput:
        coordinator: ConfiguredCluster = coordinator_of(clusters=[cluster for cluster, _ in sites])
        return DeleteCrdbInput(
            coordinator=address_of(cluster=coordinator),
            guid=str(tree.crdb_guid),
            name=tree.name,
            task_id=crdb_task_id(saga_id=saga_id, step_key=DELETE_CRDB_STEP_KEY),
            local_databases=[
                LocalDatabase(cluster=address_of(cluster=cluster), db_uid=site.db_uid)
                for cluster, site in sites
            ],
        )

    def child_deletions(self, *, sites: list[PlacedSite], tree: CrdbTree) -> list[PlannedDeletion]:
        return [
            planned.model_copy(
                update={"step_key": on_site(cluster_fqdn=cluster.fqdn, step_key=planned.step_key)}
            )
            for cluster, site in sites
            for planned in self._site_planner.user_deletions(
                cluster=cluster, tree=site.database_tree(name=tree.name)
            )
        ]


def distinct_user_names(*, sites: list[PlacedSite]) -> list[str]:
    return list(dict.fromkeys(user.user_name for _, site in sites for user in site.permissions))
