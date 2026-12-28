import logging
from operator import is_none

from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.deleted_objects import deleted_objects
from redis_enterprise_services.commands.read_results import SitePasswords, active_active_read_result
from redis_enterprise_services.commands.remaining_resources import remaining_not_done
from redis_enterprise_services.dtos.steps.removed_instance import RemovedInstance
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.exceptions.planning import InvalidRequestValueError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveDatabaseResult,
)
from redis_enterprise_services.operations.results.deleted_object import DeletedObject
from redis_enterprise_services.planning.keys import REMOVE_INSTANCE_STEP_KEY
from redis_enterprise_services.planning.placement import (
    cluster_named,
    distinct_clusters_named,
    index_of_site,
)
from redis_enterprise_services.planning.site import PlacedSite, Sites
from redis_enterprise_services.planning.site_change.site_removal_planner import (
    SiteRemoval,
    SiteRemovalPlanner,
)
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.site_change.requests.remove_crdb_site_request import RemoveCrdbSiteRequest

logger: logging.Logger = logging.getLogger(name=__name__)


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

    def prepare(self, *, request: RemoveCrdbSiteRequest) -> SiteRemoval:
        clusters: list[ConfiguredCluster] = distinct_clusters_named(
            clusters=self._clusters, fqdns=[site.cluster for site in request.crdb.sites]
        )
        leaving: ConfiguredCluster = cluster_named(clusters=self._clusters, fqdn=request.cluster)
        leaving_index: int = index_of_site(clusters=clusters, cluster=leaving)
        if clusters == [leaving]:
            raise only_site_error(leaving=leaving, database_name=request.crdb.name)
        logger.info(msg=f"removing {leaving.fqdn} from Active-Active {request.crdb.name} is prepared")
        return SiteRemoval(
            sites=Sites.of_crdb(clusters=clusters), tree=request.crdb, leaving_index=leaving_index
        )

    def task_name(self, *, prepared: SiteRemoval) -> str:
        return f"removing {prepared.leaving_site.cluster.fqdn} from Active-Active {prepared.tree.name}"

    def plan(self, *, trace_id: str, prepared: SiteRemoval) -> SagaPlan:
        return self._planner.plan(saga_id=trace_id, removal=prepared)

    def check_before_start(self, *, prepared: SiteRemoval) -> None:
        self._tree_check.ensure_exactly_the_tree(tree=prepared.tree, addresses=prepared.sites.addresses)

    def fallback_cluster_url(self, *, prepared: SiteRemoval) -> str:
        return prepared.first_remaining_site.cluster.api_url

    def succeeded_operation(self, *, trace_id: str, prepared: SiteRemoval, record: SagaRecord) -> Operation:
        return Operation(
            trace_id=trace_id,
            status=OperationStatus.SUCCEEDED,
            database=self._remaining_tree(prepared=prepared, record=record),
            deleted=self._deleted_objects(prepared=prepared, record=record),
        )

    def remaining_resources(self, *, prepared: SiteRemoval, record: SagaRecord) -> list[RemainingResource]:
        return remaining_not_done(
            planned=self._planner.planned_resources(removal=prepared),
            record=record,
        )

    def database_after_failure(
        self, *, prepared: SiteRemoval, record: SagaRecord
    ) -> ActiveActiveDatabaseResult | None:
        if is_none(record.step(key=REMOVE_INSTANCE_STEP_KEY).result):
            return None
        return self._remaining_tree(prepared=prepared, record=record)

    def cluster_of_step(self, *, prepared: SiteRemoval, step_key: str) -> ConfiguredCluster:
        if prepared.leaving_site.keys.owns(step_key=step_key):
            return prepared.leaving_site.cluster
        return Sites(members=prepared.remaining_sites).cluster_of_step(step_key=step_key)

    def _deleted_objects(self, *, prepared: SiteRemoval, record: SagaRecord) -> list[DeletedObject]:
        return [
            deleted_local_database(prepared=prepared, record=record),
            *deleted_objects(planned_deletions=self._planner.user_deletions(removal=prepared), record=record),
        ]

    def _remaining_tree(self, *, prepared: SiteRemoval, record: SagaRecord) -> ActiveActiveDatabaseResult:
        return active_active_read_result(
            guid=prepared.tree.crdb_guid,
            sites=[SitePasswords(site=site) for site in prepared.remaining_sites],
            record=record,
        )


def only_site_error(*, leaving: ConfiguredCluster, database_name: str) -> InvalidRequestValueError:
    return InvalidRequestValueError(
        message=f"{leaving.fqdn} is the only site of {database_name}, and removing it would delete the CRDB"
    )


def deleted_local_database(*, prepared: SiteRemoval, record: SagaRecord) -> DeletedObject:
    leaving: PlacedSite = prepared.leaving
    removed: RemovedInstance = record.result_of(key=REMOVE_INSTANCE_STEP_KEY, result_type=RemovedInstance)
    return DeletedObject(
        cluster_url=leaving.site.cluster.api_url,
        resource_type=ClusterResourceKind.DATABASE,
        uid=leaving.tree.db_uid,
        name=prepared.tree.name,
        already_gone=removed.already_gone,
    )


type CrdbSiteRemovalStarter = CommandStarter[RemoveCrdbSiteRequest, SiteRemoval]
