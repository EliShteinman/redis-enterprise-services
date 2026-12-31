import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.read_results import SitePasswords, active_active_read_result
from redis_enterprise_services.commands.remaining_resources import remaining_not_rolled_back
from redis_enterprise_services.crdbs.crdb_settings import CrdbSettings
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.planning.database_size_limits import DatabaseSizeLimits
from redis_enterprise_services.planning.placement import distinct_clusters_named
from redis_enterprise_services.planning.site import Sites
from redis_enterprise_services.planning.spec.crdb_changes import CrdbChanges
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.spec.differing_defaults import (
    differing_defaults_error,
    differing_fields,
)
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.planning.update.active_active_settings_planner import (
    ActiveActiveSettingsPlanner,
)
from redis_enterprise_services.planning.update.crdb_settings_check import CrdbSettingsCheck
from redis_enterprise_services.planning.update.crdb_settings_update import CrdbSettingsUpdate
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.update.requests.update_crdb_settings_request import UpdateCrdbSettingsRequest

logger: logging.Logger = logging.getLogger(name=__name__)


class PreparedCrdbSettingsUpdate(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    sites: Sites
    tree: CrdbTree
    changes: CrdbChanges
    database_values: DatabaseFields

    @property
    def update(self) -> CrdbSettingsUpdate:
        return CrdbSettingsUpdate(
            sites=self.sites,
            tree=self.tree,
            settings=CrdbSettings(database=self.database_values, crdb=self.changes.crdb_values),
        )


class ActiveActiveSettingsUpdate:
    def __init__(
        self,
        *,
        clusters: list[ConfiguredCluster],
        size_limits: DatabaseSizeLimits,
        database_defaults: DatabaseDefaults,
        tree_check: CrdbTreeCheck,
        settings_check: CrdbSettingsCheck,
        planner: ActiveActiveSettingsPlanner,
    ) -> None:
        self._clusters: list[ConfiguredCluster] = clusters
        self._size_limits: DatabaseSizeLimits = size_limits
        self._database_defaults: DatabaseDefaults = database_defaults
        self._tree_check: CrdbTreeCheck = tree_check
        self._settings_check: CrdbSettingsCheck = settings_check
        self._planner: ActiveActiveSettingsPlanner = planner

    def prepare(self, *, request: UpdateCrdbSettingsRequest) -> PreparedCrdbSettingsUpdate:
        self._size_limits.ensure_within(
            memory_size=request.changes.memory_size, shards_count=request.changes.shards_count
        )
        clusters: list[ConfiguredCluster] = distinct_clusters_named(
            clusters=self._clusters, fqdns=[site.cluster for site in request.crdb.sites]
        )
        prepared: PreparedCrdbSettingsUpdate = PreparedCrdbSettingsUpdate(
            sites=Sites.of_crdb(clusters=clusters),
            tree=request.crdb,
            changes=request.changes,
            database_values=self._same_values_on_every_site(clusters=clusters, changes=request.changes),
        )
        logger.info(
            msg=f"updating the settings of Active-Active {request.crdb.name} on "
            f"{[cluster.fqdn for cluster in clusters]} is prepared"
        )
        return prepared

    def task_name(self, *, prepared: PreparedCrdbSettingsUpdate) -> str:
        return f"updating the settings of Active-Active {prepared.tree.name}"

    def plan(self, *, trace_id: str, prepared: PreparedCrdbSettingsUpdate) -> SagaPlan:
        return self._planner.plan(saga_id=trace_id, update=prepared.update)

    def check_before_start(self, *, prepared: PreparedCrdbSettingsUpdate) -> None:
        self._tree_check.ensure_exactly_the_tree(tree=prepared.tree, addresses=prepared.sites.addresses)
        self._settings_check.ensure_reachable(
            sites=prepared.sites, tree=prepared.tree, changes=prepared.changes
        )

    def fallback_cluster_url(self, *, prepared: PreparedCrdbSettingsUpdate) -> str:
        return prepared.sites.coordinator.cluster.api_url

    def succeeded_operation(
        self, *, trace_id: str, prepared: PreparedCrdbSettingsUpdate, record: SagaRecord
    ) -> Operation:
        return Operation(
            trace_id=trace_id,
            status=OperationStatus.SUCCEEDED,
            database=active_active_read_result(
                guid=prepared.tree.crdb_guid,
                sites=[SitePasswords(site=site) for site in prepared.sites.members],
                record=record,
            ),
        )

    def database_after_failure(self, *, prepared: PreparedCrdbSettingsUpdate, record: SagaRecord) -> None:
        return None

    def remaining_resources(
        self, *, prepared: PreparedCrdbSettingsUpdate, record: SagaRecord
    ) -> list[RemainingResource]:
        return remaining_not_rolled_back(
            planned=self._planner.planned_changes(update=prepared.update), record=record
        )

    def cluster_of_step(self, *, prepared: PreparedCrdbSettingsUpdate, step_key: str) -> ConfiguredCluster:
        return prepared.sites.cluster_of_step(step_key=step_key)

    def _same_values_on_every_site(
        self, *, clusters: list[ConfiguredCluster], changes: CrdbChanges
    ) -> DatabaseFields:
        values_per_site: list[DatabaseFields] = [
            self._database_defaults.fill_in_changes(
                cluster=cluster, changes=changes, kind=DatabaseKind.ACTIVE_ACTIVE
            )
            for cluster in clusters
        ]
        differing: list[str] = differing_fields(values=values_per_site)
        if differing:
            raise differing_defaults_error(defaults="database", differing=differing, clusters=clusters)
        return values_per_site[0]


type ActiveActiveDatabaseSettingsUpdate = CommandStarter[
    UpdateCrdbSettingsRequest, PreparedCrdbSettingsUpdate
]
