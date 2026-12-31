from unittest.mock import MagicMock, create_autospec

import pytest
from tests.unit.steps.crdb.conftest import CrdbTasksOver, crdbs_returning

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_settings import CrdbSettings
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.dtos.cluster.crdb_database_config import CrdbDatabaseConfig
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.exceptions.cluster import UpdateOutcomeUnclearError
from redis_enterprise_services.steps.crdb.local_database import LocalDatabase
from redis_enterprise_services.steps.crdb.update_crdb_settings import (
    UpdateCrdbSettingsInput,
    UpdateCrdbSettingsStep,
)

STEP_INPUT: UpdateCrdbSettingsInput = UpdateCrdbSettingsInput(
    guid="g",
    databases=[
        LocalDatabase(cluster=ClusterAddress(network="net-a", api_url=f"https://{site}:9443"), db_uid=3)
        for site in ("cluster-a", "cluster-b")
    ],
    instance_ids=[1, 2],
    settings=CrdbSettings(database=DatabaseFields(eviction_policy="allkeys-lru")),
    task_id="t",
)
BEFORE: CrdbSettings = CrdbSettings(database=DatabaseFields(eviction_policy="noeviction"))


def step_reading(
    *, crdb_tasks_over: CrdbTasksOver, stored: CrdbDatabaseConfig, on_sites: str = "noeviction"
) -> tuple[UpdateCrdbSettingsStep, MagicMock]:
    repository: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
    repository.read.return_value = Crdb(guid="g", name="orders", default_db_config=stored, instances=[])
    database_fields: MagicMock = create_autospec(spec=DatabaseFieldsRepositoryOpener, instance=True)
    database_fields.open.return_value.read.return_value = DatabaseFieldsSnapshot(
        values=DatabaseFields(eviction_policy=on_sites), cluster_state_id=7
    )
    task_reads: MagicMock = MagicMock()
    task_reads.read_task.return_value = {"status": "finished"}
    task_reads.wait_until_finished.return_value = {"status": "finished"}
    step: UpdateCrdbSettingsStep = UpdateCrdbSettingsStep(
        crdbs=crdbs_returning(repository),
        database_fields=database_fields,
        crdb_tasks=crdb_tasks_over(task_reads),
    )
    return step, repository


def ignore(result: CrdbSettings) -> None:
    return None


@pytest.mark.parametrize(
    argnames=("stored", "found"),
    argvalues=[
        pytest.param(CrdbDatabaseConfig(eviction_policy="allkeys-lru"), BEFORE, id="applied"),
        pytest.param(CrdbDatabaseConfig(), None, id="not_applied"),
    ],
)
def test_the_outcome_is_found_by_what_the_crdb_holds(
    crdb_tasks_over: CrdbTasksOver, stored: CrdbDatabaseConfig, found: CrdbSettings | None
) -> None:
    step, _ = step_reading(crdb_tasks_over=crdb_tasks_over, stored=stored)

    assert (
        step.find_outcome(step_input=STEP_INPUT, kept_result=BEFORE, keep_result_if_none_kept=ignore) == found
    )


def test_undoing_sends_the_old_values_back(crdb_tasks_over: CrdbTasksOver) -> None:
    step, repository = step_reading(
        crdb_tasks_over=crdb_tasks_over, stored=CrdbDatabaseConfig(eviction_policy="allkeys-lru")
    )

    step.compensate(step_input=STEP_INPUT, result=BEFORE)

    assert repository.start_update.call_args.kwargs["change"].default_db_config == BEFORE.database


def test_a_setting_someone_changed_after_the_update_is_not_overwritten_by_the_undo(
    crdb_tasks_over: CrdbTasksOver,
) -> None:
    step, _ = step_reading(
        crdb_tasks_over=crdb_tasks_over, stored=CrdbDatabaseConfig(eviction_policy="volatile-ttl")
    )

    with pytest.raises(expected_exception=UpdateOutcomeUnclearError):
        step.compensate(step_input=STEP_INPUT, result=BEFORE)


def test_an_undo_that_did_not_reach_a_site_needs_a_person(crdb_tasks_over: CrdbTasksOver) -> None:
    step, _ = step_reading(
        crdb_tasks_over=crdb_tasks_over,
        stored=CrdbDatabaseConfig(eviction_policy="noeviction"),
        on_sites="allkeys-lru",
    )

    with pytest.raises(expected_exception=UpdateOutcomeUnclearError):
        step.compensate(step_input=STEP_INPUT, result=BEFORE)


def test_sites_that_are_restored_separately_are_not_checked_by_the_undo(
    crdb_tasks_over: CrdbTasksOver,
) -> None:
    step, repository = step_reading(
        crdb_tasks_over=crdb_tasks_over,
        stored=CrdbDatabaseConfig(eviction_policy="noeviction"),
        on_sites="allkeys-lru",
    )

    step.compensate(
        step_input=STEP_INPUT.model_copy(update={"sites_are_restored_separately": True}), result=BEFORE
    )

    repository.start_update.assert_not_called()


def test_a_crdb_that_stores_no_password_is_put_back_to_none(crdb_tasks_over: CrdbTasksOver) -> None:
    step, _ = step_reading(crdb_tasks_over=crdb_tasks_over, stored=CrdbDatabaseConfig())
    kept: list[CrdbSettings] = []

    step.execute(
        step_input=STEP_INPUT.model_copy(
            update={
                "settings": CrdbSettings(database=DatabaseFields(authentication_redis_pass="new")),
                "sites_are_restored_separately": True,
            }
        ),
        keep_result=lambda result: kept.append(result),
    )

    assert kept == [CrdbSettings(database=DatabaseFields(authentication_redis_pass=""))]
