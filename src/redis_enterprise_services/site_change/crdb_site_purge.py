import logging

from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.deleted_objects import deleted_objects
from redis_enterprise_services.commands.remaining_resources import remaining_not_done
from redis_enterprise_services.dtos.steps.removed_instance import RemovedInstance
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.deleted_object import DeletedObject
from redis_enterprise_services.planning.keys import PURGE_INSTANCE_STEP_KEY
from redis_enterprise_services.planning.placement import cluster_named
from redis_enterprise_services.planning.site import Site
from redis_enterprise_services.planning.site_change.site_purge_planner import SitePurge, SitePurgePlanner
from redis_enterprise_services.planning.tree_check.detached_site_check import DetachedSiteCheck
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.site_change.requests.purge_crdb_site_request import PurgeCrdbSiteRequest

logger: logging.Logger = logging.getLogger(name=__name__)


class CrdbSitePurge:
    def __init__(
        self,
        *,
        clusters: list[ConfiguredCluster],
        detached_site_check: DetachedSiteCheck,
        planner: SitePurgePlanner,
    ) -> None:
        self._clusters: list[ConfiguredCluster] = clusters
        self._detached_site_check: DetachedSiteCheck = detached_site_check
        self._planner: SitePurgePlanner = planner

    def prepare(self, *, request: PurgeCrdbSiteRequest) -> SitePurge:
        cluster: ConfiguredCluster = cluster_named(clusters=self._clusters, fqdn=request.site.cluster)
        purge: SitePurge = SitePurge(
            site=Site.of_crdb(cluster=cluster),
            tree=request.site,
            crdb_guid=request.crdb_guid,
            database_name=request.name,
        )
        logger.info(msg=f"{self.task_name(prepared=purge)} is prepared")
        return purge

    def task_name(self, *, prepared: SitePurge) -> str:
        return f"purging Active-Active {prepared.database_name} from {prepared.site.cluster.fqdn}"

    def plan(self, *, trace_id: str, prepared: SitePurge) -> SagaPlan:
        return self._planner.plan(saga_id=trace_id, purge=prepared)

    def check_before_start(self, *, prepared: SitePurge) -> None:
        self._detached_site_check.ensure_detached(
            address=prepared.site.address,
            site=prepared.tree,
            guid=str(prepared.crdb_guid),
            database_name=prepared.database_name,
        )

    def fallback_cluster_url(self, *, prepared: SitePurge) -> str:
        return prepared.site.cluster.api_url

    def succeeded_operation(self, *, trace_id: str, prepared: SitePurge, record: SagaRecord) -> Operation:
        return Operation(
            trace_id=trace_id,
            status=OperationStatus.SUCCEEDED,
            deleted=[
                purged_database(purge=prepared, record=record),
                *deleted_objects(
                    planned_deletions=self._planner.user_deletions(purge=prepared), record=record
                ),
            ],
        )

    def remaining_resources(self, *, prepared: SitePurge, record: SagaRecord) -> list[RemainingResource]:
        return remaining_not_done(planned=self._planner.planned_resources(purge=prepared), record=record)

    def database_after_failure(self, *, prepared: SitePurge, record: SagaRecord) -> None:
        return None

    def cluster_of_step(self, *, prepared: SitePurge, step_key: str) -> ConfiguredCluster:
        return prepared.site.cluster


def purged_database(*, purge: SitePurge, record: SagaRecord) -> DeletedObject:
    purged: RemovedInstance = record.result_of(key=PURGE_INSTANCE_STEP_KEY, result_type=RemovedInstance)
    return DeletedObject(
        cluster_url=purge.site.cluster.api_url,
        resource_type=ClusterResourceKind.DATABASE,
        uid=purge.tree.db_uid,
        name=purge.database_name,
        already_gone=purged.already_gone,
    )


type CrdbSitePurgeStarter = CommandStarter[PurgeCrdbSiteRequest, SitePurge]
