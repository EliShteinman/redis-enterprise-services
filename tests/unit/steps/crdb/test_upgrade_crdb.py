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
from redis_enterprise_services.dtos.steps.upgraded_version import UpgradedVersion
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import (
    CrdbTaskFailedError,
    UpdateOutcomeUnclearError,
    ValuesNotHeldError,
)
from redis_enterprise_services.steps.crdb.grow_crdb_shards import LocalDatabase
from redis_enterprise_services.steps.crdb.upgrade_crdb import UpgradeCrdbInput, UpgradeCrdbStep

STEP_INPUT: UpgradeCrdbInput = UpgradeCrdbInput(
    guid="g",
    databases=[
        LocalDatabase(cluster=ClusterAddress(network="net-a", api_url=f"https://{site}:9443"), uid=3)
        for site in ("cluster-a", "cluster-b")
    ],
    version="8.6",
    task_id="t",
)


def step_leaving(*, versions: tuple[str, str], task_error: CrdbTaskFailedError | None) -> UpgradeCrdbStep:
    crdb_tasks: MagicMock = create_autospec(spec=CrdbTasks, instance=True)
    crdb_tasks.send_and_wait.side_effect = task_error
    database_fields: MagicMock = create_autospec(spec=DatabaseFieldsRepositoryOpener, instance=True)
    database_fields.open.return_value.read.side_effect = [
        DatabaseFieldsSnapshot(values=DatabaseFields(version=version), cluster_state_id=7)
        for version in versions
    ]
    return UpgradeCrdbStep(
        crdbs=crdbs_returning(create_autospec(spec=RestCrdbRepository, instance=True)),
        database_fields=database_fields,
        crdb_tasks=crdb_tasks,
    )


FAILED: CrdbTaskFailedError = CrdbTaskFailedError(message="failed", cluster_error_code=None)


@pytest.mark.parametrize(
    argnames=("versions", "task_error", "raised"),
    argvalues=[
        pytest.param(("8.4.0", "8.4.0"), FAILED, CrdbTaskFailedError, id="failed_and_no_site_changed"),
        pytest.param(("8.6.2", "8.4.0"), FAILED, UpdateOutcomeUnclearError, id="failed_after_one_site"),
        pytest.param(("8.6.2", "8.4.0"), None, ValuesNotHeldError, id="ended_with_one_site_behind"),
    ],
)
def test_an_upgrade_that_did_not_reach_every_site_keeps_no_result(
    versions: tuple[str, str],
    task_error: CrdbTaskFailedError | None,
    raised: type[RedisEnterpriseServicesError],
) -> None:
    kept: list[UpgradedVersion] = []

    with pytest.raises(expected_exception=raised):
        step_leaving(versions=versions, task_error=task_error).execute(
            step_input=STEP_INPUT, keep_result=lambda result: kept.append(result)
        )

    assert kept == []


def test_an_upgrade_that_reached_every_site_keeps_the_new_version() -> None:
    kept: list[UpgradedVersion] = []

    step_leaving(versions=("8.6.2", "8.6.2"), task_error=None).execute(
        step_input=STEP_INPUT, keep_result=lambda result: kept.append(result)
    )

    assert kept == [UpgradedVersion(version="8.6")]
