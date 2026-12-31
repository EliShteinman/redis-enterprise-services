import logging

from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.remaining_resources import remaining_not_done
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.detached_site import DetachedSite
from redis_enterprise_services.planning.site import PlacedSite, Sites
from redis_enterprise_services.planning.site_change.forced_site_removal_planner import (
    ForcedSiteRemovalPlanner,
)
from redis_enterprise_services.planning.site_change.site_removal_planner import SiteRemoval
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.planning.tree_check.silent_site_check import SilentSiteCheck
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.site_change.leaving_site import (
    prepared_site_removal,
    remaining_sites_result,
)
from redis_enterprise_services.site_change.requests.force_remove_crdb_site_request import (
    ForceRemoveCrdbSiteRequest,
)

logger: logging.Logger = logging.getLogger(name=__name__)


class CrdbForcedSiteRemoval:
    def __init__(
        self,
        *,
        clusters: list[ConfiguredCluster],
        tree_check: CrdbTreeCheck,
        silent_site_check: SilentSiteCheck,
        planner: ForcedSiteRemovalPlanner,
    ) -> None:
        self._clusters: list[ConfiguredCluster] = clusters
        self._tree_check: CrdbTreeCheck = tree_check
        self._silent_site_check: SilentSiteCheck = silent_site_check
        self._planner: ForcedSiteRemovalPlanner = planner

    def prepare(self, *, request: ForceRemoveCrdbSiteRequest) -> SiteRemoval:
        removal: SiteRemoval = prepared_site_removal(
            configured=self._clusters, tree=request.crdb, leaving_fqdn=request.cluster
        )
        logger.info(msg=f"{self.task_name(prepared=removal)} is prepared")
        return removal

    def task_name(self, *, prepared: SiteRemoval) -> str:
        return (
            f"removing {prepared.leaving_site.cluster.fqdn} by force from Active-Active {prepared.tree.name}"
        )

    def plan(self, *, trace_id: str, prepared: SiteRemoval) -> SagaPlan:
        return self._planner.plan(saga_id=trace_id, removal=prepared)

    def check_before_start(self, *, prepared: SiteRemoval) -> None:
        self._tree_check.ensure_the_tree_except_on(
            unread_index=prepared.leaving_index, tree=prepared.tree, addresses=prepared.sites.addresses
        )
        self._silent_site_check.ensure_silent(
            address=prepared.leaving_site.address, guid=str(prepared.tree.crdb_guid)
        )

    def fallback_cluster_url(self, *, prepared: SiteRemoval) -> str:
        return prepared.first_remaining_site.cluster.api_url

    def succeeded_operation(self, *, trace_id: str, prepared: SiteRemoval, record: SagaRecord) -> Operation:
        return Operation(
            trace_id=trace_id,
            status=OperationStatus.SUCCEEDED,
            database=remaining_sites_result(removal=prepared, record=record),
            detached_site=detached_site_of(removal=prepared),
        )

    def remaining_resources(self, *, prepared: SiteRemoval, record: SagaRecord) -> list[RemainingResource]:
        return remaining_not_done(planned=self._planner.planned_resources(removal=prepared), record=record)

    def database_after_failure(self, *, prepared: SiteRemoval, record: SagaRecord) -> None:
        return None

    def cluster_of_step(self, *, prepared: SiteRemoval, step_key: str) -> ConfiguredCluster:
        return Sites(members=prepared.remaining_sites).cluster_of_step(step_key=step_key)


def detached_site_of(*, removal: SiteRemoval) -> DetachedSite:
    leaving: PlacedSite = removal.leaving
    return DetachedSite.model_validate(obj=leaving.tree.model_dump())


type CrdbForcedSiteRemovalStarter = CommandStarter[ForceRemoveCrdbSiteRequest, SiteRemoval]
