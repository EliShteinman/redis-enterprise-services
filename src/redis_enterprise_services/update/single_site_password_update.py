import logging

from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.database_results import database_read, database_result
from redis_enterprise_services.commands.read_results import read_permissions
from redis_enterprise_services.commands.remaining_resources import remaining_not_rolled_back
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.database_result import DatabaseResult
from redis_enterprise_services.planning.placement import cluster_named
from redis_enterprise_services.planning.site import Site
from redis_enterprise_services.planning.tree_check.database_tree_check import DatabaseTreeCheck
from redis_enterprise_services.planning.update.default_user_password_rules import DefaultUserPasswordRules
from redis_enterprise_services.planning.update.single_site_settings_planner import (
    SettingsUpdate,
    SingleSiteSettingsPlanner,
)
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.update.requests.update_database_password_request import (
    UpdateDatabasePasswordRequest,
)

logger: logging.Logger = logging.getLogger(name=__name__)


class SingleSitePasswordUpdate:
    def __init__(
        self,
        *,
        clusters: list[ConfiguredCluster],
        tree_check: DatabaseTreeCheck,
        password_rules: DefaultUserPasswordRules,
        planner: SingleSiteSettingsPlanner,
    ) -> None:
        self._clusters: list[ConfiguredCluster] = clusters
        self._tree_check: DatabaseTreeCheck = tree_check
        self._password_rules: DefaultUserPasswordRules = password_rules
        self._planner: SingleSiteSettingsPlanner = planner

    def prepare(self, *, request: UpdateDatabasePasswordRequest) -> SettingsUpdate:
        self._password_rules.ensure_valid(password=request.password)
        cluster: ConfiguredCluster = cluster_named(clusters=self._clusters, fqdn=request.target.cluster)
        logger.info(
            msg=f"changing the default user's password of {request.database.name} on {cluster.fqdn} "
            "is prepared"
        )
        return SettingsUpdate(
            site=Site.alone(cluster=cluster),
            tree=request.database,
            values=DatabaseFields(authentication_redis_pass=request.password),
        )

    def task_name(self, *, prepared: SettingsUpdate) -> str:
        return f"changing the default user's password of {prepared.tree.name}"

    def plan(self, *, trace_id: str, prepared: SettingsUpdate) -> SagaPlan:
        return self._planner.plan(update=prepared)

    def check_before_start(self, *, prepared: SettingsUpdate) -> None:
        self._tree_check.ensure_exactly_the_tree(address=prepared.site.address, tree=prepared.tree)

    def fallback_cluster_url(self, *, prepared: SettingsUpdate) -> str:
        return prepared.site.cluster.api_url

    def succeeded_operation(
        self, *, trace_id: str, prepared: SettingsUpdate, record: SagaRecord
    ) -> Operation:
        return Operation(
            trace_id=trace_id,
            status=OperationStatus.SUCCEEDED,
            database=self._database_result(prepared=prepared, record=record),
        )

    def database_after_failure(self, *, prepared: SettingsUpdate, record: SagaRecord) -> None:
        return None

    def remaining_resources(self, *, prepared: SettingsUpdate, record: SagaRecord) -> list[RemainingResource]:
        return remaining_not_rolled_back(
            planned=self._planner.planned_changes(update=prepared), record=record
        )

    def cluster_of_step(self, *, prepared: SettingsUpdate, step_key: str) -> ConfiguredCluster:
        return prepared.site.cluster

    def _database_result(self, *, prepared: SettingsUpdate, record: SagaRecord) -> DatabaseResult:
        return database_result(
            cluster=prepared.site.cluster,
            database_fields=database_read(record=record, keys=prepared.site.keys),
            permissions=read_permissions(record=record, keys=prepared.site.keys, passwords={}),
        )


type SingleSiteDatabasePasswordUpdate = CommandStarter[UpdateDatabasePasswordRequest, SettingsUpdate]
