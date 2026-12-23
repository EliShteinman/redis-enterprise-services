from unittest.mock import MagicMock, create_autospec

import pytest
from tests.unit.steps.crdb.conftest import crdbs_returning

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_tasks import CrdbTasks
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.dtos.cluster.crdb_task import CrdbTask
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.dtos.steps.upgraded_version import UpgradedVersion
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import (
    ClusterRejectedRequestError,
    CrdbTaskFailedError,
    UpdateOutcomeUnclearError,
    UpdateUnconfirmedError,
    ValuesNotHeldError,
)
from redis_enterprise_services.steps.crdb.local_database import LocalDatabase
from redis_enterprise_services.steps.crdb.upgrade_crdb import UpgradeCrdbInput, UpgradeCrdbStep

STEP_INPUT: UpgradeCrdbInput = UpgradeCrdbInput(
    guid="g",
    databases=[
        LocalDatabase(cluster=ClusterAddress(network="net-a", api_url=f"https://{site}:9443"), db_uid=3)
        for site in ("cluster-a", "cluster-b")
    ],
    version="8.6",
    task_id="t",
)


type SiteState = str | DatabaseFields | Exception

REFUSED: ClusterRejectedRequestError = ClusterRejectedRequestError(
    message="refused", cluster_status_code=403, cluster_error_code=None
)


def site_on(site: str | DatabaseFields) -> DatabaseFields:
    return site if isinstance(site, DatabaseFields) else DatabaseFields(version=site, status="active")


MOVING: DatabaseFields = DatabaseFields(version="8.4.0", redis_version="8.6", status="active")
NOT_ACTIVE: DatabaseFields = DatabaseFields(version="8.4.0", status="active-change-pending")


def step_leaving(
    *,
    versions: tuple[SiteState, SiteState],
    task_error: CrdbTaskFailedError | None,
    is_sent: bool = True,
) -> UpgradeCrdbStep:
    crdb_tasks: MagicMock = create_autospec(spec=CrdbTasks, instance=True)
    crdb_tasks.send_and_wait.side_effect = task_error
    crdb_tasks.finish_if_sent.side_effect = task_error
    crdb_tasks.finish_if_sent.return_value = CrdbTask(status="finished") if is_sent else None
    database_fields: MagicMock = create_autospec(spec=DatabaseFieldsRepositoryOpener, instance=True)
    database_fields.open.return_value.read.side_effect = [
        site
        if isinstance(site, Exception)
        else DatabaseFieldsSnapshot(values=site_on(site), cluster_state_id=7)
        for site in versions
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
        pytest.param(("8.6.2", "8.4.0"), None, UpdateOutcomeUnclearError, id="ended_with_one_site_behind"),
        pytest.param(("8.4.0", "8.4.0"), None, ValuesNotHeldError, id="ended_and_no_site_changed"),
        pytest.param(("8.6.2", REFUSED), None, UpdateUnconfirmedError, id="a_site_could_not_be_read"),
        pytest.param(("8.4.0", MOVING), FAILED, UpdateOutcomeUnclearError, id="a_site_is_moving"),
        pytest.param(("8.4.0", NOT_ACTIVE), FAILED, UpdateOutcomeUnclearError, id="a_site_is_not_active"),
    ],
)
def test_an_upgrade_that_did_not_reach_every_site_keeps_no_result(
    versions: tuple[SiteState, SiteState],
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


@pytest.mark.parametrize(
    argnames=("versions", "is_sent", "found"),
    argvalues=[
        pytest.param(("8.6.2", "8.6.2"), True, UpgradedVersion(version="8.6"), id="the_task_ended"),
        pytest.param(("8.4.0", "8.4.0"), False, None, id="the_task_is_not_known"),
    ],
)
def test_an_unknown_outcome_is_decided_by_the_task(
    versions: tuple[str, str], is_sent: bool, found: UpgradedVersion | None
) -> None:
    step: UpgradeCrdbStep = step_leaving(versions=versions, task_error=None, is_sent=is_sent)

    assert (
        step.find_outcome(
            step_input=STEP_INPUT, kept_result=None, keep_result_if_none_kept=lambda result: None
        )
        == found
    )


def test_finding_a_failed_task_after_one_site_moved_needs_a_person() -> None:
    with pytest.raises(expected_exception=UpdateOutcomeUnclearError):
        step_leaving(versions=("8.6.2", "8.4.0"), task_error=FAILED).find_outcome(
            step_input=STEP_INPUT, kept_result=None, keep_result_if_none_kept=lambda result: None
        )
