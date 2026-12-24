import logging
from functools import partial
from typing import ClassVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.dtos.steps.removed_instance import RemovedInstance
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import SingleSiteDeletionPlanner
from redis_enterprise_services.planning.keys import (
    PURGE_INSTANCE_STEP_KEY,
    crdb_task_id,
    lock_keys,
    locked_user_names,
)
from redis_enterprise_services.planning.planned_resource import (
    PlannedDeletion,
    PlannedResource,
    planned_resources_of,
)
from redis_enterprise_services.planning.site import Site
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, SiteTree
from redis_enterprise_services.planning.step_inputs import fixed_input
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep, SagaPlan
from redis_enterprise_services.steps.crdb.local_database import LocalDatabase
from redis_enterprise_services.steps.crdb.purge_crdb_instance import PurgeCrdbInstanceInput

logger: logging.Logger = logging.getLogger(name=__name__)


class SitePurge(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    site: Site
    tree: SiteTree
    crdb_guid: UUID
    database_name: str

    @property
    def database_tree(self) -> DatabaseTree:
        return self.tree.database_tree(name=self.database_name)


class SitePurgePlanner:
    def __init__(
        self,
        *,
        purge_instance: SagaStep[PurgeCrdbInstanceInput, RemovedInstance],
        deletion_planner: SingleSiteDeletionPlanner,
    ) -> None:
        self._purge_instance: SagaStep[PurgeCrdbInstanceInput, RemovedInstance] = purge_instance
        self._deletion_planner: SingleSiteDeletionPlanner = deletion_planner

    def plan(self, *, saga_id: str, purge: SitePurge) -> SagaPlan:
        steps: list[AnyPlannedStep] = [
            self._purge_instance_step(saga_id=saga_id, purge=purge),
            *(
                self._deletion_planner.planned_step(planned=planned)
                for planned in self.user_deletions(purge=purge)
            ),
        ]
        logger.info(
            msg=f"purging {purge.database_name} from {purge.site.cluster.fqdn} plans {len(steps)} steps"
        )
        return SagaPlan(steps=steps, lock_keys=purge_lock_keys(purge=purge))

    def user_deletions(self, *, purge: SitePurge) -> list[PlannedDeletion]:
        return self._deletion_planner.user_deletions(site=purge.site, tree=purge.database_tree)

    def planned_resources(self, *, purge: SitePurge) -> list[PlannedResource]:
        return [
            purged_database_resource(purge=purge),
            *planned_resources_of(deletions=self.user_deletions(purge=purge)),
        ]

    def _purge_instance_step(self, *, saga_id: str, purge: SitePurge) -> AnyPlannedStep:
        return PlannedStep(
            key=PURGE_INSTANCE_STEP_KEY,
            step=self._purge_instance,
            build_input=partial(
                fixed_input,
                step_input=PurgeCrdbInstanceInput(
                    guid=str(purge.crdb_guid),
                    instance_id=purge.tree.instance_id,
                    local_database=LocalDatabase(cluster=purge.site.address, db_uid=purge.tree.db_uid),
                    task_id=crdb_task_id(saga_id=saga_id, step_key=PURGE_INSTANCE_STEP_KEY),
                ),
            ),
        )


def purged_database_resource(*, purge: SitePurge) -> PlannedResource:
    return PlannedResource(
        step_key=PURGE_INSTANCE_STEP_KEY,
        cluster_url=purge.site.cluster.api_url,
        resource_type=ClusterResourceKind.DATABASE,
        name=purge.database_name,
        uid=purge.tree.db_uid,
        crdb_guid=purge.crdb_guid,
    )


def purge_lock_keys(*, purge: SitePurge) -> list[str]:
    return lock_keys(
        clusters=[purge.site.cluster],
        database_name=purge.database_name,
        user_names=locked_user_names(trees=[purge.database_tree], user_names=[]),
    )
