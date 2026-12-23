import logging

from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.database_results import database_read, database_result
from redis_enterprise_services.commands.read_results import read_permissions
from redis_enterprise_services.commands.remaining_resources import remaining_not_rolled_back
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.database_result import DatabaseResult
from redis_enterprise_services.planning.placement import cluster_named
from redis_enterprise_services.planning.site import Site
from redis_enterprise_services.planning.tree_check.database_tree_check import DatabaseTreeCheck
from redis_enterprise_services.planning.update.single_site_upgrade_planner import (
    DatabaseUpgrade,
    SingleSiteUpgradePlanner,
)
from redis_enterprise_services.planning.update.version_check import VersionCheck
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.steps.crdb.local_database import LocalDatabase
from redis_enterprise_services.update.requests.upgrade_database_request import UpgradeDatabaseRequest

logger: logging.Logger = logging.getLogger(name=__name__)


class SingleSiteUpgrade:
    def __init__(
        self,
        *,
        clusters: list[ConfiguredCluster],
        tree_check: DatabaseTreeCheck,
        version_check: VersionCheck,
        planner: SingleSiteUpgradePlanner,
    ) -> None:
        self._clusters: list[ConfiguredCluster] = clusters
        self._tree_check: DatabaseTreeCheck = tree_check
        self._version_check: VersionCheck = version_check
        self._planner: SingleSiteUpgradePlanner = planner

    def prepare(self, *, request: UpgradeDatabaseRequest) -> DatabaseUpgrade:
        cluster: ConfiguredCluster = cluster_named(clusters=self._clusters, fqdn=request.target.cluster)
        logger.info(
            msg=f"upgrading {request.database.name} on {cluster.fqdn} to Redis {request.version} is prepared"
        )
        return DatabaseUpgrade(
            site=Site.alone(cluster=cluster), tree=request.database, version=request.version
        )

    def task_name(self, *, prepared: DatabaseUpgrade) -> str:
        return f"upgrading {prepared.tree.name}"

    def plan(self, *, trace_id: str, prepared: DatabaseUpgrade) -> SagaPlan:
        return self._planner.plan(upgrade=prepared)

    def check_before_start(self, *, prepared: DatabaseUpgrade) -> None:
        self._tree_check.ensure_exactly_the_tree(address=prepared.site.address, tree=prepared.tree)
        self._version_check.ensure_upgradable(
            database_name=prepared.tree.name,
            databases=[LocalDatabase(cluster=prepared.site.address, db_uid=prepared.tree.db_uid)],
            version=prepared.version,
        )

    def fallback_cluster_url(self, *, prepared: DatabaseUpgrade) -> str:
        return prepared.site.cluster.api_url

    def succeeded_operation(
        self, *, trace_id: str, prepared: DatabaseUpgrade, record: SagaRecord
    ) -> Operation:
        return Operation(
            trace_id=trace_id,
            status=OperationStatus.SUCCEEDED,
            database=self._database_result(prepared=prepared, record=record),
        )

    def database_after_failure(self, *, prepared: DatabaseUpgrade, record: SagaRecord) -> None:
        return None

    def remaining_resources(
        self, *, prepared: DatabaseUpgrade, record: SagaRecord
    ) -> list[RemainingResource]:
        return remaining_not_rolled_back(
            planned=self._planner.planned_changes(upgrade=prepared), record=record
        )

    def cluster_of_step(self, *, prepared: DatabaseUpgrade, step_key: str) -> ConfiguredCluster:
        return prepared.site.cluster

    def _database_result(self, *, prepared: DatabaseUpgrade, record: SagaRecord) -> DatabaseResult:
        return database_result(
            cluster=prepared.site.cluster,
            database_fields=database_read(record=record, keys=prepared.site.keys),
            permissions=read_permissions(record=record, keys=prepared.site.keys, passwords={}),
        )


type SingleSiteDatabaseUpgrade = CommandStarter[UpgradeDatabaseRequest, DatabaseUpgrade]
