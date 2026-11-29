import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.deletion.deletion_result import deleted_objects, remaining_deletions
from redis_enterprise_services.deletion.requests.delete_database_request import DeleteDatabaseRequest
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.enums.saga import SagaStatus
from redis_enterprise_services.exceptions.planning import NoMatchingClusterError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.planning.database_tree_check import DatabaseTreeCheck
from redis_enterprise_services.planning.placement import address_of
from redis_enterprise_services.planning.single_site_deletion_planner import (
    PlannedDeletion,
    SingleSiteDeletionPlanner,
)
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan

logger: logging.Logger = logging.getLogger(name=__name__)


class PreparedDeletion(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ConfiguredCluster
    tree: DatabaseTree


class SingleSiteDeletion:
    def __init__(
        self,
        *,
        clusters: list[ConfiguredCluster],
        target_resolver: ClusterTargetResolver,
        tree_check: DatabaseTreeCheck,
        planner: SingleSiteDeletionPlanner,
    ) -> None:
        self._clusters: list[ConfiguredCluster] = clusters
        self._target_resolver: ClusterTargetResolver = target_resolver
        self._tree_check: DatabaseTreeCheck = tree_check
        self._planner: SingleSiteDeletionPlanner = planner

    def prepare(self, *, request: DeleteDatabaseRequest) -> PreparedDeletion:
        cluster: ConfiguredCluster = cluster_named(clusters=self._clusters, fqdn=request.target.cluster)
        logger.info(msg=f"deleting {request.database.name} on {cluster.fqdn} is prepared")
        return PreparedDeletion(cluster=cluster, tree=request.database)

    def task_name(self, *, prepared: PreparedDeletion) -> str:
        return f"deleting {prepared.tree.name}"

    def plan(self, *, trace_id: str, prepared: PreparedDeletion) -> SagaPlan:
        return self._planner.plan(cluster=prepared.cluster, tree=prepared.tree)

    def check_before_start(self, *, prepared: PreparedDeletion) -> None:
        self._tree_check.ensure_only_the_tree(
            target=self._target_resolver.target_for(address=address_of(cluster=prepared.cluster)),
            tree=prepared.tree,
        )

    def fallback_cluster_url(self, *, prepared: PreparedDeletion) -> str:
        return prepared.cluster.api_url

    def succeeded_operation(
        self, *, trace_id: str, prepared: PreparedDeletion, record: SagaRecord
    ) -> Operation:
        return Operation(
            trace_id=trace_id,
            status=OperationStatus.SUCCEEDED,
            deleted=deleted_objects(planned_deletions=self._planned(prepared=prepared), record=record),
        )

    def remaining_resources(
        self, *, prepared: PreparedDeletion, record: SagaRecord, errors: ErrorSettings
    ) -> list[RemainingResource]:
        if record.status is SagaStatus.ROLLED_BACK:
            return []
        return remaining_deletions(
            planned_deletions=self._planned(prepared=prepared), record=record, errors=errors
        )

    def cluster_of_step(self, *, prepared: PreparedDeletion, step_key: str) -> ConfiguredCluster:
        return prepared.cluster

    def _planned(self, *, prepared: PreparedDeletion) -> list[PlannedDeletion]:
        return self._planner.planned_deletions(cluster=prepared.cluster, tree=prepared.tree)


def cluster_named(*, clusters: list[ConfiguredCluster], fqdn: str) -> ConfiguredCluster:
    for cluster in clusters:
        if cluster.fqdn.lower() == fqdn.lower():
            return cluster
    message: str = f"no cluster with FQDN {fqdn} is configured"
    logger.warning(msg=message)
    raise NoMatchingClusterError(message=message)


type SingleSiteDatabaseDeletion = CommandStarter[DeleteDatabaseRequest, PreparedDeletion]
