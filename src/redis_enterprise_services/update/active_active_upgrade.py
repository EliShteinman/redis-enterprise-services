import logging

from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.read_results import SitePasswords, active_active_read_result
from redis_enterprise_services.commands.remaining_resources import remaining_not_rolled_back
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.planning.placement import distinct_clusters_named
from redis_enterprise_services.planning.site import Sites
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.planning.update.active_active_upgrade_planner import (
    ActiveActiveUpgradePlanner,
    CrdbUpgrade,
)
from redis_enterprise_services.planning.update.version_check import DatabaseOnSite, VersionCheck
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.update.requests.upgrade_crdb_request import UpgradeCrdbRequest

logger: logging.Logger = logging.getLogger(name=__name__)


class ActiveActiveUpgrade:
    def __init__(
        self,
        *,
        clusters: list[ConfiguredCluster],
        tree_check: CrdbTreeCheck,
        version_check: VersionCheck,
        planner: ActiveActiveUpgradePlanner,
    ) -> None:
        self._clusters: list[ConfiguredCluster] = clusters
        self._tree_check: CrdbTreeCheck = tree_check
        self._version_check: VersionCheck = version_check
        self._planner: ActiveActiveUpgradePlanner = planner

    def prepare(self, *, request: UpgradeCrdbRequest) -> CrdbUpgrade:
        clusters: list[ConfiguredCluster] = distinct_clusters_named(
            clusters=self._clusters, fqdns=[site.cluster for site in request.crdb.sites]
        )
        logger.info(
            msg=f"upgrading Active-Active {request.crdb.name} on {[cluster.fqdn for cluster in clusters]} "
            f"to Redis {request.version} is prepared"
        )
        return CrdbUpgrade(sites=Sites.of_crdb(clusters=clusters), tree=request.crdb, version=request.version)

    def task_name(self, *, prepared: CrdbUpgrade) -> str:
        return f"upgrading Active-Active {prepared.tree.name}"

    def plan(self, *, trace_id: str, prepared: CrdbUpgrade) -> SagaPlan:
        return self._planner.plan(saga_id=trace_id, upgrade=prepared)

    def check_before_start(self, *, prepared: CrdbUpgrade) -> None:
        self._tree_check.ensure_exactly_the_tree(tree=prepared.tree, addresses=prepared.sites.addresses)
        self._version_check.ensure_upgradable(
            database_name=prepared.tree.name,
            databases=[
                DatabaseOnSite(cluster=site.address, uid=tree.db_uid) for site, tree in prepared.placed_sites
            ],
            version=prepared.version,
        )

    def fallback_cluster_url(self, *, prepared: CrdbUpgrade) -> str:
        return prepared.sites.coordinator.cluster.api_url

    def succeeded_operation(self, *, trace_id: str, prepared: CrdbUpgrade, record: SagaRecord) -> Operation:
        return Operation(
            trace_id=trace_id,
            status=OperationStatus.SUCCEEDED,
            database=active_active_read_result(
                guid=prepared.tree.crdb_guid,
                sites=[SitePasswords(site=site) for site in prepared.sites.members],
                record=record,
            ),
        )

    def database_after_failure(self, *, prepared: CrdbUpgrade, record: SagaRecord) -> None:
        return None

    def remaining_resources(self, *, prepared: CrdbUpgrade, record: SagaRecord) -> list[RemainingResource]:
        return remaining_not_rolled_back(
            planned=self._planner.planned_changes(upgrade=prepared), record=record
        )

    def cluster_of_step(self, *, prepared: CrdbUpgrade, step_key: str) -> ConfiguredCluster:
        return prepared.sites.cluster_of_step(step_key=step_key)


type ActiveActiveDatabaseUpgrade = CommandStarter[UpgradeCrdbRequest, CrdbUpgrade]
