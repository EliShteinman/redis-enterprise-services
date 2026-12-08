import logging
from collections.abc import Iterator
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.step_errors import public_code_and_message
from redis_enterprise_services.deletion.requests.delete_database_request import DeleteDatabaseRequest
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.enums.saga import StepStatus
from redis_enterprise_services.exceptions.planning import NoMatchingClusterError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.deleted_object import DeletedObject
from redis_enterprise_services.planning.database_tree_check import DatabaseTreeCheck
from redis_enterprise_services.planning.placement import address_of
from redis_enterprise_services.planning.planned_resource import PlannedDeletion
from redis_enterprise_services.planning.single_site_deletion_planner import SingleSiteDeletionPlanner
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree
from redis_enterprise_services.resources.models import DeletedResource
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepRecord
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
        tree_check: DatabaseTreeCheck,
        planner: SingleSiteDeletionPlanner,
    ) -> None:
        self._clusters: list[ConfiguredCluster] = clusters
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
        self._tree_check.ensure_exactly_the_tree(
            address=address_of(cluster=prepared.cluster), tree=prepared.tree
        )

    def fallback_cluster_url(self, *, prepared: PreparedDeletion) -> str:
        return prepared.cluster.api_url

    def succeeded_operation(
        self, *, trace_id: str, prepared: PreparedDeletion, record: SagaRecord
    ) -> Operation:
        return Operation(
            trace_id=trace_id,
            status=OperationStatus.SUCCEEDED,
            deleted=[
                deleted_object(cluster=prepared.cluster, planned=planned, step=step)
                for planned, step in self._planned_with_steps(prepared=prepared, record=record)
            ],
        )

    def remaining_resources(
        self, *, prepared: PreparedDeletion, record: SagaRecord
    ) -> list[RemainingResource]:
        return [
            not_deleted_resource(cluster=prepared.cluster, planned=planned, step=step)
            for planned, step in self._planned_with_steps(prepared=prepared, record=record)
            if step.status is not StepStatus.DONE
        ]

    def cluster_of_step(self, *, prepared: PreparedDeletion, step_key: str) -> ConfiguredCluster:
        return prepared.cluster

    def _planned_with_steps(
        self, *, prepared: PreparedDeletion, record: SagaRecord
    ) -> Iterator[tuple[PlannedDeletion, StepRecord]]:
        return (
            (planned, record.step(key=planned.step_key))
            for planned in self._planner.planned_deletions(cluster=prepared.cluster, tree=prepared.tree)
        )


def cluster_named(*, clusters: list[ConfiguredCluster], fqdn: str) -> ConfiguredCluster:
    for cluster in clusters:
        if cluster.fqdn.lower() == fqdn.lower():
            return cluster
    message: str = f"no cluster with FQDN {fqdn} is configured"
    logger.warning(msg=message)
    raise NoMatchingClusterError(message=message)


def deleted_object(
    *, cluster: ConfiguredCluster, planned: PlannedDeletion, step: StepRecord
) -> DeletedObject:
    result: DeletedResource = DeletedResource.model_validate(step.result)
    return DeletedObject(
        cluster_url=cluster.api_url,
        resource_type=planned.resource_type,
        uid=result.uid,
        name=result.name,
        already_gone=result.already_gone,
    )


def not_deleted_resource(
    *, cluster: ConfiguredCluster, planned: PlannedDeletion, step: StepRecord
) -> RemainingResource:
    return RemainingResource(
        cluster_url=cluster.api_url,
        resource_type=planned.resource_type,
        name=planned.deletion.name,
        uid=planned.deletion.uid,
        last_error=public_code_and_message(error=step.last_error()),
    )


type SingleSiteDatabaseDeletion = CommandStarter[DeleteDatabaseRequest, PreparedDeletion]
