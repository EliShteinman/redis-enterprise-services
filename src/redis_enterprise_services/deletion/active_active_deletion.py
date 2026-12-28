import logging
from operator import is_not_none
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.remaining_deletions import remaining_deletions
from redis_enterprise_services.commands.step_errors import public_code_and_message
from redis_enterprise_services.deletion.deletion_result import deleted_objects
from redis_enterprise_services.deletion.requests.delete_crdb_request import DeleteCrdbRequest
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.enums.saga import StepStatus
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.deleted_object import DeletedObject
from redis_enterprise_services.planning.deletion.active_active_deletion_planner import (
    ActiveActiveDeletionPlanner,
)
from redis_enterprise_services.planning.keys import DELETE_CRDB_STEP_KEY
from redis_enterprise_services.planning.placement import distinct_clusters_named
from redis_enterprise_services.planning.planned_resource import PlannedDeletion
from redis_enterprise_services.planning.site import PlacedSite, Sites
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.steps.crdb.delete_crdb import DeletedCrdb

logger: logging.Logger = logging.getLogger(name=__name__)


class PreparedCrdbDeletion(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    sites: Sites
    tree: CrdbTree

    @property
    def placed_sites(self) -> list[PlacedSite]:
        return self.sites.placed(trees=self.tree.sites)

    @property
    def coordinator(self) -> ConfiguredCluster:
        return self.sites.coordinator.cluster


class ActiveActiveDeletion:
    def __init__(
        self,
        *,
        clusters: list[ConfiguredCluster],
        tree_check: CrdbTreeCheck,
        planner: ActiveActiveDeletionPlanner,
    ) -> None:
        self._clusters: list[ConfiguredCluster] = clusters
        self._tree_check: CrdbTreeCheck = tree_check
        self._planner: ActiveActiveDeletionPlanner = planner

    def prepare(self, *, request: DeleteCrdbRequest) -> PreparedCrdbDeletion:
        clusters: list[ConfiguredCluster] = distinct_clusters_named(
            clusters=self._clusters, fqdns=[site.cluster for site in request.crdb.sites]
        )
        logger.info(
            msg=f"deleting Active-Active {request.crdb.name} on {[cluster.fqdn for cluster in clusters]} "
            "is prepared"
        )
        return PreparedCrdbDeletion(sites=Sites.of_crdb(clusters=clusters), tree=request.crdb)

    def task_name(self, *, prepared: PreparedCrdbDeletion) -> str:
        return f"deleting Active-Active {prepared.tree.name}"

    def plan(self, *, trace_id: str, prepared: PreparedCrdbDeletion) -> SagaPlan:
        return self._planner.plan(saga_id=trace_id, sites=prepared.placed_sites, tree=prepared.tree)

    def check_before_start(self, *, prepared: PreparedCrdbDeletion) -> None:
        self._tree_check.ensure_exactly_the_tree(
            tree=prepared.tree,
            addresses=prepared.sites.addresses,
        )

    def fallback_cluster_url(self, *, prepared: PreparedCrdbDeletion) -> str:
        return prepared.coordinator.api_url

    def succeeded_operation(
        self, *, trace_id: str, prepared: PreparedCrdbDeletion, record: SagaRecord
    ) -> Operation:
        crdb: DeletedCrdb = record.result_of(key=DELETE_CRDB_STEP_KEY, result_type=DeletedCrdb)
        return Operation(
            trace_id=trace_id,
            status=OperationStatus.SUCCEEDED,
            deleted=[
                *deleted_crdb_and_its_databases(prepared=prepared, crdb=crdb),
                *deleted_objects(planned_deletions=self._children(prepared=prepared), record=record),
            ],
        )

    def remaining_resources(
        self, *, prepared: PreparedCrdbDeletion, record: SagaRecord
    ) -> list[RemainingResource]:
        remaining_crdb: list[RemainingResource] = self._remaining_of_the_crdb(
            prepared=prepared, crdb_step=record.step(key=DELETE_CRDB_STEP_KEY)
        )
        return remaining_crdb + remaining_deletions(
            planned_deletions=self._children(prepared=prepared), record=record
        )

    def _remaining_of_the_crdb(
        self, *, prepared: PreparedCrdbDeletion, crdb_step: StepRecord
    ) -> list[RemainingResource]:
        if crdb_step.status is StepStatus.DONE:
            return []
        last_error: str | None = public_code_and_message(error=crdb_step.last_error())
        if is_not_none(crdb_step.result):
            return remaining_local_databases(
                prepared=prepared, crdb=DeletedCrdb.model_validate(crdb_step.result), last_error=last_error
            )
        return remaining_crdb_and_its_databases(prepared=prepared, last_error=last_error)

    def database_after_failure(self, *, prepared: PreparedCrdbDeletion, record: SagaRecord) -> None:
        return None

    def cluster_of_step(self, *, prepared: PreparedCrdbDeletion, step_key: str) -> ConfiguredCluster:
        return prepared.sites.cluster_of_step(step_key=step_key)

    def _children(self, *, prepared: PreparedCrdbDeletion) -> list[PlannedDeletion]:
        return self._planner.child_deletions(sites=prepared.placed_sites, tree=prepared.tree)


def deleted_crdb_and_its_databases(
    *, prepared: PreparedCrdbDeletion, crdb: DeletedCrdb
) -> list[DeletedObject]:
    return [
        deleted_crdb(prepared=prepared, crdb=crdb),
        *deleted_databases_of_the_crdb(prepared=prepared, crdb=crdb),
    ]


def deleted_crdb(*, prepared: PreparedCrdbDeletion, crdb: DeletedCrdb) -> DeletedObject:
    return DeletedObject(
        cluster_url=prepared.coordinator.api_url,
        resource_type=ClusterResourceKind.CRDB,
        uid=None,
        crdb_guid=prepared.tree.crdb_guid,
        name=crdb.name,
        already_gone=crdb.already_gone,
    )


def deleted_databases_of_the_crdb(
    *, prepared: PreparedCrdbDeletion, crdb: DeletedCrdb
) -> list[DeletedObject]:
    return [
        DeletedObject(
            cluster_url=placed.site.cluster.api_url,
            resource_type=ClusterResourceKind.DATABASE,
            uid=placed.tree.db_uid,
            name=crdb.name,
            already_gone=crdb.already_gone,
        )
        for placed in prepared.placed_sites
    ]


def remaining_local_databases(
    *, prepared: PreparedCrdbDeletion, crdb: DeletedCrdb, last_error: str | None
) -> list[RemainingResource]:
    return [
        RemainingResource(
            cluster_url=local.cluster.api_url,
            resource_type=ClusterResourceKind.DATABASE,
            name=prepared.tree.name,
            uid=local.db_uid,
            last_error=last_error,
        )
        for local in crdb.local_databases_not_known_gone
    ]


def remaining_crdb_and_its_databases(
    *, prepared: PreparedCrdbDeletion, last_error: str | None
) -> list[RemainingResource]:
    return [
        crdb_not_deleted(prepared=prepared, last_error=last_error),
        *databases_of_the_crdb_not_deleted(prepared=prepared),
    ]


def crdb_not_deleted(*, prepared: PreparedCrdbDeletion, last_error: str | None) -> RemainingResource:
    return RemainingResource(
        cluster_url=prepared.coordinator.api_url,
        resource_type=ClusterResourceKind.CRDB,
        name=prepared.tree.name,
        uid=None,
        crdb_guid=prepared.tree.crdb_guid,
        last_error=last_error,
    )


def databases_of_the_crdb_not_deleted(*, prepared: PreparedCrdbDeletion) -> list[RemainingResource]:
    return [
        RemainingResource(
            cluster_url=placed.site.cluster.api_url,
            resource_type=ClusterResourceKind.DATABASE,
            name=prepared.tree.name,
            uid=placed.tree.db_uid,
            last_error=None,
        )
        for placed in prepared.placed_sites
    ]


type ActiveActiveDatabaseDeletion = CommandStarter[DeleteCrdbRequest, PreparedCrdbDeletion]
