from unittest.mock import create_autospec
from uuid import UUID

import pytest
from tests.unit.planning.site_change.site_change_fixtures import cluster

from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.enums.saga import SagaStatus, StepKind, StepStatus
from redis_enterprise_services.exceptions.planning import InvalidRequestValueError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.results.deleted_object import DeletedObject
from redis_enterprise_services.planning.site_change.site_removal_planner import SiteRemovalPlanner
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepRecord
from redis_enterprise_services.site_change.crdb_site_removal import (
    CrdbSiteRemoval,
    PreparedSiteRemoval,
    deleted_local_database,
)
from redis_enterprise_services.site_change.requests.remove_crdb_site_request import RemoveCrdbSiteRequest
from redis_enterprise_services.steps.crdb.remove_crdb_instance import RemovedInstance

CLUSTERS: list[ConfiguredCluster] = [cluster(name="a"), cluster(name="b"), cluster(name="c")]
SITE_A: SiteTree = SiteTree(cluster="cluster-a.net-a", instance_id=1, db_uid=3, permissions=[])
SITE_B: SiteTree = SiteTree(cluster="cluster-b.net-a", instance_id=2, db_uid=5, permissions=[])
GUID: UUID = UUID("d71cefce-4e31-41fd-b654-37cbb2f39a01")


def removal() -> CrdbSiteRemoval:
    return CrdbSiteRemoval(
        clusters=CLUSTERS,
        tree_check=create_autospec(spec=CrdbTreeCheck, instance=True),
        planner=create_autospec(spec=SiteRemovalPlanner, instance=True),
    )


def request_removing(*, fqdn: str, sites: list[SiteTree]) -> RemoveCrdbSiteRequest:
    return RemoveCrdbSiteRequest(crdb=CrdbTree(crdb_guid=GUID, name="orders", sites=sites), cluster=fqdn)


def test_a_cluster_that_is_not_a_site_is_refused() -> None:
    with pytest.raises(InvalidRequestValueError):
        removal().prepare(request=request_removing(fqdn="cluster-c.net-a", sites=[SITE_A, SITE_B]))


def test_the_only_site_is_refused() -> None:
    with pytest.raises(InvalidRequestValueError):
        removal().prepare(request=request_removing(fqdn="cluster-a.net-a", sites=[SITE_A]))


def test_a_crdb_step_belongs_to_the_first_remaining_site_when_the_first_site_leaves() -> None:
    prepared: PreparedSiteRemoval = removal().prepare(
        request=request_removing(fqdn="cluster-a.net-a", sites=[SITE_A, SITE_B])
    )

    assert removal().cluster_of_step(prepared=prepared, step_key="read-crdb").fqdn == "cluster-b.net-a"


def record_with_removal(*, result: RemovedInstance | None, status: StepStatus) -> SagaRecord:
    return SagaRecord(
        saga_id="t",
        status=SagaStatus.REQUIRES_MANUAL_INTERVENTION,
        steps=[
            StepRecord(
                key="remove-instance",
                kind=StepKind.PIVOT,
                status=status,
                result=None if result is None else result.model_dump(mode="json"),
            )
        ],
    )


def prepared_removing_b() -> PreparedSiteRemoval:
    return removal().prepare(request=request_removing(fqdn="cluster-b.net-a", sites=[SITE_A, SITE_B]))


def test_no_database_is_returned_while_the_instance_has_not_left() -> None:
    record: SagaRecord = record_with_removal(result=None, status=StepStatus.FAILED)

    assert removal().database_after_failure(prepared=prepared_removing_b(), record=record) is None


def test_the_leaving_local_database_is_reported_with_its_tree_uid_and_the_step_s_already_gone() -> None:
    record: SagaRecord = record_with_removal(
        result=RemovedInstance(instance_id=2, already_gone=True), status=StepStatus.DONE
    )

    assert deleted_local_database(prepared=prepared_removing_b(), record=record) == DeletedObject(
        cluster_url="https://cluster-b.net-a:9443",
        resource_type=ClusterResourceKind.DATABASE,
        uid=5,
        name="orders",
        already_gone=True,
    )
