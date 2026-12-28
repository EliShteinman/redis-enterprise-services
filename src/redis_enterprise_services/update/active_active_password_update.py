import logging

from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.read_results import SitePasswords, active_active_read_result
from redis_enterprise_services.commands.remaining_resources import remaining_not_rolled_back
from redis_enterprise_services.crdbs.crdb_settings import CrdbSettings
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.planning.placement import distinct_clusters_named
from redis_enterprise_services.planning.site import Sites
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.planning.update.active_active_settings_planner import (
    ActiveActiveSettingsPlanner,
)
from redis_enterprise_services.planning.update.crdb_settings_update import CrdbSettingsUpdate
from redis_enterprise_services.planning.update.default_user_password_rules import DefaultUserPasswordRules
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.update.requests.update_crdb_password_request import (
    UpdateCrdbPasswordRequest,
)

logger: logging.Logger = logging.getLogger(name=__name__)


class ActiveActivePasswordUpdate:
    def __init__(
        self,
        *,
        clusters: list[ConfiguredCluster],
        tree_check: CrdbTreeCheck,
        password_rules: DefaultUserPasswordRules,
        planner: ActiveActiveSettingsPlanner,
    ) -> None:
        self._clusters: list[ConfiguredCluster] = clusters
        self._tree_check: CrdbTreeCheck = tree_check
        self._password_rules: DefaultUserPasswordRules = password_rules
        self._planner: ActiveActiveSettingsPlanner = planner

    def prepare(self, *, request: UpdateCrdbPasswordRequest) -> CrdbSettingsUpdate:
        self._password_rules.ensure_valid(password=request.password)
        clusters: list[ConfiguredCluster] = distinct_clusters_named(
            clusters=self._clusters, fqdns=[site.cluster for site in request.crdb.sites]
        )
        logger.info(
            msg=f"changing the default user's password of Active-Active {request.crdb.name} on "
            f"{[cluster.fqdn for cluster in clusters]} is prepared"
        )
        password: DatabaseFields = DatabaseFields(authentication_redis_pass=request.password)
        return CrdbSettingsUpdate(
            sites=Sites.of_crdb(clusters=clusters),
            tree=request.crdb,
            settings=CrdbSettings(database=password),
            values_set_on_every_site=password,
        )

    def task_name(self, *, prepared: CrdbSettingsUpdate) -> str:
        return f"changing the default user's password of Active-Active {prepared.tree.name}"

    def plan(self, *, trace_id: str, prepared: CrdbSettingsUpdate) -> SagaPlan:
        return self._planner.plan(saga_id=trace_id, update=prepared)

    def check_before_start(self, *, prepared: CrdbSettingsUpdate) -> None:
        self._tree_check.ensure_exactly_the_tree(tree=prepared.tree, addresses=prepared.sites.addresses)

    def fallback_cluster_url(self, *, prepared: CrdbSettingsUpdate) -> str:
        return prepared.sites.coordinator.cluster.api_url

    def succeeded_operation(
        self, *, trace_id: str, prepared: CrdbSettingsUpdate, record: SagaRecord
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

    def database_after_failure(self, *, prepared: CrdbSettingsUpdate, record: SagaRecord) -> None:
        return None

    def remaining_resources(
        self, *, prepared: CrdbSettingsUpdate, record: SagaRecord
    ) -> list[RemainingResource]:
        return remaining_not_rolled_back(
            planned=self._planner.planned_changes(update=prepared), record=record
        )

    def cluster_of_step(self, *, prepared: CrdbSettingsUpdate, step_key: str) -> ConfiguredCluster:
        return prepared.sites.cluster_of_step(step_key=step_key)


type CrdbPasswordUpdate = CommandStarter[UpdateCrdbPasswordRequest, CrdbSettingsUpdate]
