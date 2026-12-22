from unittest.mock import MagicMock, create_autospec

import pytest
from tests.unit.steps.crdb.conftest import crdbs_returning

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_tasks import CrdbTasks
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import CrdbTaskFailedError, UpdateOutcomeUnclearError
from redis_enterprise_services.steps.crdb.grow_crdb_shards import (
    GrowCrdbShardsInput,
    GrowCrdbShardsStep,
    GrownShards,
    LocalDatabase,
)

STEP_INPUT: GrowCrdbShardsInput = GrowCrdbShardsInput(
    guid="g",
    databases=[
        LocalDatabase(cluster=ClusterAddress(network="net-a", api_url=f"https://{site}:9443"), uid=3)
        for site in ("cluster-a", "cluster-b")
    ],
    shards_count=4,
    task_id="t",
)


def step_whose_task_failed(*, shards_after: tuple[int, int]) -> GrowCrdbShardsStep:
    crdb_tasks: MagicMock = create_autospec(spec=CrdbTasks, instance=True)
    crdb_tasks.send_and_wait.side_effect = CrdbTaskFailedError(message="failed", cluster_error_code=None)
    database_fields: MagicMock = create_autospec(spec=DatabaseFieldsRepositoryOpener, instance=True)
    database_fields.open.return_value.read.side_effect = [
        DatabaseFieldsSnapshot(values=DatabaseFields(shards_count=count), cluster_state_id=7)
        for count in shards_after
    ]
    return GrowCrdbShardsStep(
        crdbs=crdbs_returning(create_autospec(spec=RestCrdbRepository, instance=True)),
        database_fields=database_fields,
        crdb_tasks=crdb_tasks,
    )


@pytest.mark.parametrize(
    argnames=("shards_after", "raised"),
    argvalues=[
        pytest.param((2, 2), CrdbTaskFailedError, id="no_site_grew_so_the_rest_is_undone"),
        pytest.param((2, 4), UpdateOutcomeUnclearError, id="one_site_grew_so_it_needs_a_person"),
    ],
)
def test_a_failed_task_is_a_clean_failure_only_when_no_site_grew(
    shards_after: tuple[int, int], raised: type[RedisEnterpriseServicesError]
) -> None:
    kept: list[GrownShards] = []

    with pytest.raises(expected_exception=raised):
        step_whose_task_failed(shards_after=shards_after).execute(
            step_input=STEP_INPUT, keep_result=lambda result: kept.append(result)
        )

    assert kept == []
