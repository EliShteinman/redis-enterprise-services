import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.deleted_objects import deleted_objects
from redis_enterprise_services.commands.read_results import active_active_read_result
from redis_enterprise_services.commands.remaining_resources import remaining_not_done
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.enums.saga import SagaStatus, StepStatus
from redis_enterprise_services.exceptions.planning import InvalidRequestValueError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveDatabaseResult,
)
from redis_enterprise_services.operations.results.deleted_object import DeletedObject
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import planned_resources_of
from redis_enterprise_services.planning.keys import REMOVE_INSTANCE_STEP_KEY
from redis_enterprise_services.planning.placement import cluster_named, reject_a_cluster_named_by_two_sites
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.planning.site import PlacedSite, Sites
from redis_enterprise_services.planning.site_change.site_removal_planner import SiteRemovalPlanner
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.site_change.requests.remove_crdb_site_request import RemoveCrdbSiteRequest
from redis_enterprise_services.steps.crdb.remove_crdb_instance import RemovedInstance

logger: logging.Logger = logging.getLogger(name=__name__)


class PreparedSiteRemoval(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    sites: Sites
    tree: CrdbTree
    leaving_index: int

    def leaving(self) -> PlacedSite:
        return self.sites.placed(trees=self.tree.sites)[self.leaving_index]

    def remaining(self) -> list[PlacedSite]:
        placed: list[PlacedSite] = self.sites.placed(trees=self.tree.sites)
        return placed[: self.leaving_index] + placed[self.leaving_index + 1 :]


class CrdbSiteRemoval:
    def __init__(
        self,
        *,
        clusters: list[ConfiguredCluster],
        tree_check: CrdbTreeCheck,
        planner: SiteRemovalPlanner,
    ) -> None:
        self._clusters: list[ConfiguredCluster] = clusters
        self._tree_check: CrdbTreeCheck = tree_check
        self._planner: SiteRemovalPlanner = planner

    def prepare(self, *, request: RemoveCrdbSiteRequest) -> PreparedSiteRemoval:
        clusters: list[ConfiguredCluster] = [
            cluster_named(clusters=self._clusters, fqdn=site.cluster) for site in request.crdb.sites
        ]
        reject_a_cluster_named_by_two_sites(clusters=clusters)
        leaving: ConfiguredCluster = cluster_named(clusters=self._clusters, fqdn=request.cluster)
        leaving_index: int = index_of_site(clusters=clusters, cluster=leaving)
        if len(clusters) == 1:
            raise InvalidRequestValueError(
                message=f"{leaving.fqdn} is the only site of {request.crdb.name}, and removing it would "
                "delete the CRDB"
            )
        logger.info(msg=f"removing {leaving.fqdn} from Active-Active {request.crdb.name} is prepared")
        return PreparedSiteRemoval(
            sites=Sites.of_crdb(clusters=clusters), tree=request.crdb, leaving_index=leaving_index
        )

    def task_name(self, *, prepared: PreparedSiteRemoval) -> str:
        return f"removing {prepared.leaving()[0].cluster.fqdn} from Active-Active {prepared.tree.name}"

    def plan(self, *, trace_id: str, prepared: PreparedSiteRemoval) -> SagaPlan:
        return self._planner.plan(
            saga_id=trace_id, remaining=prepared.remaining(), leaving=prepared.leaving(), tree=prepared.tree
        )

    def check_before_start(self, *, prepared: PreparedSiteRemoval) -> None:
        self._tree_check.ensure_the_whole_tree(
            tree=prepared.tree,
            addresses=prepared.sites.addresses,
            kept_user_names={user.user_name for site in prepared.tree.sites for user in site.permissions},
        )

    def fallback_cluster_url(self, *, prepared: PreparedSiteRemoval) -> str:
        return prepared.remaining()[0][0].cluster.api_url

    def succeeded_operation(
        self, *, trace_id: str, prepared: PreparedSiteRemoval, record: SagaRecord
    ) -> Operation:
        return Operation(
            trace_id=trace_id,
            status=OperationStatus.SUCCEEDED,
            database=self._remaining_tree(prepared=prepared, record=record),
            deleted=[
                self._deleted_local_database(prepared=prepared, record=record),
                *deleted_objects(
                    planned_deletions=self._planner.user_deletions(
                        leaving=prepared.leaving(), tree=prepared.tree
                    ),
                    record=record,
                ),
            ],
        )

    def remaining_resources(
        self, *, prepared: PreparedSiteRemoval, record: SagaRecord
    ) -> list[RemainingResource]:
        if record.status is SagaStatus.ROLLED_BACK:
            return []
        return remaining_not_done(planned=self._planned_resources(prepared=prepared), record=record)

    def database_after_failure(
        self, *, prepared: PreparedSiteRemoval, record: SagaRecord
    ) -> ActiveActiveDatabaseResult | None:
        if record.step(key=REMOVE_INSTANCE_STEP_KEY).status is not StepStatus.DONE:
            return None
        return self._remaining_tree(prepared=prepared, record=record)

    def cluster_of_step(self, *, prepared: PreparedSiteRemoval, step_key: str) -> ConfiguredCluster:
        leaving_site, _ = prepared.leaving()
        if leaving_site.keys.owns(step_key=step_key):
            return leaving_site.cluster
        return Sites(members=[site for site, _ in prepared.remaining()]).cluster_of_step(step_key=step_key)

    def _remaining_tree(
        self, *, prepared: PreparedSiteRemoval, record: SagaRecord
    ) -> ActiveActiveDatabaseResult:
        return active_active_read_result(
            guid=str(prepared.tree.crdb_guid),
            sites=[site for site, _ in prepared.remaining()],
            record=record,
            passwords_by_fqdn={},
        )

    def _deleted_local_database(self, *, prepared: PreparedSiteRemoval, record: SagaRecord) -> DeletedObject:
        site, site_tree = prepared.leaving()
        removed: RemovedInstance = RemovedInstance.model_validate(
            obj=record.step(key=REMOVE_INSTANCE_STEP_KEY).result
        )
        return DeletedObject(
            cluster_url=site.cluster.api_url,
            resource_type=ClusterResourceKind.DATABASE,
            uid=site_tree.db_uid,
            name=prepared.tree.name,
            already_gone=removed.already_gone,
        )

    def _planned_resources(self, *, prepared: PreparedSiteRemoval) -> list[PlannedResource]:
        site, site_tree = prepared.leaving()
        return [
            PlannedResource(
                step_key=REMOVE_INSTANCE_STEP_KEY,
                cluster_url=site.cluster.api_url,
                resource_type=ClusterResourceKind.DATABASE,
                name=prepared.tree.name,
                uid=site_tree.db_uid,
                crdb_guid=prepared.tree.crdb_guid,
            ),
            *planned_resources_of(
                deletions=self._planner.user_deletions(leaving=prepared.leaving(), tree=prepared.tree)
            ),
        ]


def index_of_site(*, clusters: list[ConfiguredCluster], cluster: ConfiguredCluster) -> int:
    for index, site_cluster in enumerate(clusters):
        if site_cluster.api_url == cluster.api_url:
            return index
    raise InvalidRequestValueError(message=f"{cluster.fqdn} is not a site of this CRDB")


type CrdbSiteRemovalStarter = CommandStarter[RemoveCrdbSiteRequest, PreparedSiteRemoval]
