import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.database_results import database_read, database_result
from redis_enterprise_services.commands.read_results import read_permissions
from redis_enterprise_services.commands.remaining_resources import remaining_not_rolled_back
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.database_result import DatabaseResult
from redis_enterprise_services.planning.database_size_limits import DatabaseSizeLimits
from redis_enterprise_services.planning.placement import cluster_named
from redis_enterprise_services.planning.site import Site
from redis_enterprise_services.planning.spec.database_changes import DatabaseChanges
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree
from redis_enterprise_services.planning.tree_check.database_tree_check import DatabaseTreeCheck
from redis_enterprise_services.planning.update.database_settings_check import DatabaseSettingsCheck
from redis_enterprise_services.planning.update.single_site_settings_planner import (
    SettingsUpdate,
    SingleSiteSettingsPlanner,
)
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.update.requests.update_database_settings_request import (
    UpdateDatabaseSettingsRequest,
)

logger: logging.Logger = logging.getLogger(name=__name__)


class PreparedSettingsUpdate(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    site: Site
    tree: DatabaseTree
    changes: DatabaseChanges
    values_to_send: DatabaseFields

    @property
    def update(self) -> SettingsUpdate:
        return SettingsUpdate(site=self.site, tree=self.tree, values=self.values_to_send)


class SingleSiteSettingsUpdate:
    def __init__(
        self,
        *,
        clusters: list[ConfiguredCluster],
        size_limits: DatabaseSizeLimits,
        database_defaults: DatabaseDefaults,
        tree_check: DatabaseTreeCheck,
        settings_check: DatabaseSettingsCheck,
        planner: SingleSiteSettingsPlanner,
    ) -> None:
        self._clusters: list[ConfiguredCluster] = clusters
        self._size_limits: DatabaseSizeLimits = size_limits
        self._database_defaults: DatabaseDefaults = database_defaults
        self._tree_check: DatabaseTreeCheck = tree_check
        self._settings_check: DatabaseSettingsCheck = settings_check
        self._planner: SingleSiteSettingsPlanner = planner

    def prepare(self, *, request: UpdateDatabaseSettingsRequest) -> PreparedSettingsUpdate:
        self._size_limits.ensure_within(
            memory_size=request.changes.memory_size, shards_count=request.changes.shards_count
        )
        cluster: ConfiguredCluster = cluster_named(clusters=self._clusters, fqdn=request.target.cluster)
        values_to_send: DatabaseFields = self._database_defaults.fill_in_changes(
            cluster=cluster, changes=request.changes, kind=DatabaseKind.SINGLE_SITE
        )
        logger.info(msg=f"updating the settings of {request.database.name} on {cluster.fqdn} is prepared")
        return PreparedSettingsUpdate(
            site=Site.alone(cluster=cluster),
            tree=request.database,
            changes=request.changes,
            values_to_send=values_to_send,
        )

    def task_name(self, *, prepared: PreparedSettingsUpdate) -> str:
        return f"updating the settings of {prepared.tree.name}"

    def plan(self, *, trace_id: str, prepared: PreparedSettingsUpdate) -> SagaPlan:
        return self._planner.plan(update=prepared.update)

    def check_before_start(self, *, prepared: PreparedSettingsUpdate) -> None:
        self._tree_check.ensure_exactly_the_tree(address=prepared.site.address, tree=prepared.tree)
        self._settings_check.ensure_reachable(
            address=prepared.site.address, tree=prepared.tree, changes=prepared.changes
        )

    def fallback_cluster_url(self, *, prepared: PreparedSettingsUpdate) -> str:
        return prepared.site.cluster.api_url

    def succeeded_operation(
        self, *, trace_id: str, prepared: PreparedSettingsUpdate, record: SagaRecord
    ) -> Operation:
        return Operation(
            trace_id=trace_id,
            status=OperationStatus.SUCCEEDED,
            database=self._database_result(prepared=prepared, record=record),
        )

    def database_after_failure(self, *, prepared: PreparedSettingsUpdate, record: SagaRecord) -> None:
        return None

    def remaining_resources(
        self, *, prepared: PreparedSettingsUpdate, record: SagaRecord
    ) -> list[RemainingResource]:
        return remaining_not_rolled_back(
            planned=self._planner.planned_changes(update=prepared.update), record=record
        )

    def cluster_of_step(self, *, prepared: PreparedSettingsUpdate, step_key: str) -> ConfiguredCluster:
        return prepared.site.cluster

    def _database_result(self, *, prepared: PreparedSettingsUpdate, record: SagaRecord) -> DatabaseResult:
        return database_result(
            cluster=prepared.site.cluster,
            database_fields=database_read(record=record, keys=prepared.site.keys),
            permissions=read_permissions(record=record, keys=prepared.site.keys, passwords={}),
        )


type SingleSiteDatabaseSettingsUpdate = CommandStarter[UpdateDatabaseSettingsRequest, PreparedSettingsUpdate]
