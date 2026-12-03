import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.step_errors import public_code_and_message
from redis_enterprise_services.deletion.deletion_result import deleted_objects, remaining_deletions
from redis_enterprise_services.deletion.requests.delete_crdb_request import DeleteCrdbRequest
from redis_enterprise_services.deletion.single_site_deletion import cluster_named
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.enums.saga import SagaStatus, StepStatus
from redis_enterprise_services.exceptions.planning import DuplicateSitesError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.deleted_object import DeletedObject
from redis_enterprise_services.planning.active_active_deletion_planner import (
    ActiveActiveDeletionPlanner,
    PlacedSite,
)
from redis_enterprise_services.planning.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.planning.keys import DELETE_CRDB_STEP_KEY, SITE_KEY_SEPARATOR
from redis_enterprise_services.planning.placement import address_of
from redis_enterprise_services.planning.single_site_deletion_planner import PlannedDeletion
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.sequences.repeated_values import repeated_values
from redis_enterprise_services.steps.crdb.delete_crdb import DeletedCrdb

logger: logging.Logger = logging.getLogger(name=__name__)


class PreparedCrdbDeletion(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    clusters: list[ConfiguredCluster]
    tree: CrdbTree

    def placed_sites(self) -> list[PlacedSite]:
        return list(zip(self.clusters, self.tree.sites, strict=True))

    def coordinator(self) -> ConfiguredCluster:
        return self.clusters[0]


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
        clusters: list[ConfiguredCluster] = [
            cluster_named(clusters=self._clusters, fqdn=site.cluster) for site in request.crdb.sites
        ]
        reject_a_cluster_named_by_two_sites(clusters=clusters)
        logger.info(
            msg=f"deleting Active-Active {request.crdb.name} on {[c.fqdn for c in clusters]} is prepared"
        )
        return PreparedCrdbDeletion(clusters=clusters, tree=request.crdb)

    def task_name(self, *, prepared: PreparedCrdbDeletion) -> str:
        return f"deleting Active-Active {prepared.tree.name}"

    def plan(self, *, trace_id: str, prepared: PreparedCrdbDeletion) -> SagaPlan:
        return self._planner.plan(saga_id=trace_id, sites=prepared.placed_sites(), tree=prepared.tree)

    def check_before_start(self, *, prepared: PreparedCrdbDeletion) -> None:
        self._tree_check.ensure_only_the_tree(
            tree=prepared.tree,
            addresses=[address_of(cluster=cluster) for cluster in prepared.clusters],
        )

    def fallback_cluster_url(self, *, prepared: PreparedCrdbDeletion) -> str:
        return prepared.coordinator().api_url

    def succeeded_operation(
        self, *, trace_id: str, prepared: PreparedCrdbDeletion, record: SagaRecord
    ) -> Operation:
        crdb: DeletedCrdb = DeletedCrdb.model_validate(record.step(key=DELETE_CRDB_STEP_KEY).result)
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
        if record.status is SagaStatus.ROLLED_BACK:
            return []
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
        if crdb_step.result is not None:
            return remaining_local_databases(
                prepared=prepared, crdb=DeletedCrdb.model_validate(crdb_step.result), last_error=last_error
            )
        return remaining_crdb_and_its_databases(prepared=prepared, last_error=last_error)

    def cluster_of_step(self, *, prepared: PreparedCrdbDeletion, step_key: str) -> ConfiguredCluster:
        for cluster in prepared.clusters:
            if step_key.startswith(f"{cluster.fqdn}{SITE_KEY_SEPARATOR}"):
                return cluster
        return prepared.coordinator()

    def _children(self, *, prepared: PreparedCrdbDeletion) -> list[PlannedDeletion]:
        return self._planner.child_deletions(sites=prepared.placed_sites(), tree=prepared.tree)


def reject_a_cluster_named_by_two_sites(*, clusters: list[ConfiguredCluster]) -> None:
    repeated: set[str] = repeated_values(values=[cluster.api_url for cluster in clusters])
    if repeated:
        raise DuplicateSitesError(message=f"more than one site names the same cluster: {sorted(repeated)}")


def deleted_crdb_and_its_databases(
    *, prepared: PreparedCrdbDeletion, crdb: DeletedCrdb
) -> list[DeletedObject]:
    return [
        DeletedObject(
            cluster_url=prepared.coordinator().api_url,
            resource_type=ClusterResourceKind.CRDB,
            uid=None,
            crdb_guid=prepared.tree.crdb_guid,
            name=crdb.name,
            already_gone=crdb.already_gone,
        ),
        *(
            DeletedObject(
                cluster_url=cluster.api_url,
                resource_type=ClusterResourceKind.DATABASE,
                uid=site.db_uid,
                name=crdb.name,
                already_gone=crdb.already_gone,
            )
            for cluster, site in prepared.placed_sites()
        ),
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
        RemainingResource(
            cluster_url=prepared.coordinator().api_url,
            resource_type=ClusterResourceKind.CRDB,
            name=prepared.tree.name,
            uid=None,
            crdb_guid=prepared.tree.crdb_guid,
            last_error=last_error,
        ),
        *(
            RemainingResource(
                cluster_url=cluster.api_url,
                resource_type=ClusterResourceKind.DATABASE,
                name=prepared.tree.name,
                uid=site.db_uid,
                last_error=None,
            )
            for cluster, site in prepared.placed_sites()
        ),
    ]


type ActiveActiveDatabaseDeletion = CommandStarter[DeleteCrdbRequest, PreparedCrdbDeletion]
