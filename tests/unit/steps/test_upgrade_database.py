from unittest.mock import MagicMock, create_autospec

import pytest

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.databases.database_activation_waiter import DatabaseActivationWaiter
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.dtos.cluster.cluster_objects import ActionStarted
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.dtos.steps.upgraded_version import UpgradedVersion
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import (
    ClusterActionFailedError,
    ClusterRejectedRequestError,
    DatabaseActivationTimeoutError,
    UpdateOutcomeUnclearError,
    UpdateUnconfirmedError,
    ValuesNotHeldError,
)
from redis_enterprise_services.resources.resource_update_waiter import ResourceUpdateWaiter
from redis_enterprise_services.steps.upgrade_database import UpgradeDatabaseInput, UpgradeDatabaseStep

STEP_INPUT: UpgradeDatabaseInput = UpgradeDatabaseInput(
    cluster=ClusterAddress(network="net-a", api_url="https://cluster-a:9443"), uid=7, version="8.6"
)
FAILED: ClusterActionFailedError = ClusterActionFailedError(message="failed")
REFUSED: ClusterRejectedRequestError = ClusterRejectedRequestError(
    message="refused", cluster_status_code=404, cluster_error_code=None
)


def step_ending_on(
    *,
    version: str,
    action_error: RedisEnterpriseServicesError | None = None,
    redis_version: str | None = None,
    action_uid: str | None = "a",
    activation_error: RedisEnterpriseServicesError | None = None,
) -> UpgradeDatabaseStep:
    repositories: MagicMock = create_autospec(spec=DatabaseFieldsRepositoryOpener, instance=True)
    repositories.open.return_value.start_upgrade.return_value = ActionStarted(action_uid=action_uid)
    activation_waiter: MagicMock = create_autospec(spec=DatabaseActivationWaiter, instance=True)
    activation_waiter.wait_until_active.return_value = DatabaseFieldsSnapshot(
        values=DatabaseFields(version=version, redis_version=redis_version), cluster_state_id=7
    )
    activation_waiter.wait_until_active.side_effect = activation_error
    upgrade_waiter: MagicMock = create_autospec(spec=ResourceUpdateWaiter, instance=True)
    upgrade_waiter.wait_for_pending_update.side_effect = action_error
    return UpgradeDatabaseStep(
        repositories=repositories, upgrade_waiter=upgrade_waiter, activation_waiter=activation_waiter
    )


@pytest.mark.parametrize(
    argnames="action_error", argvalues=[None, REFUSED], ids=["ended", "the_action_could_not_be_read"]
)
def test_an_upgrade_that_reached_the_version_keeps_it(
    action_error: RedisEnterpriseServicesError | None,
) -> None:
    kept: list[UpgradedVersion] = []

    step_ending_on(version="8.6.2", action_error=action_error).execute(
        step_input=STEP_INPUT, keep_result=lambda result: kept.append(result)
    )

    assert kept == [UpgradedVersion(version="8.6")]


@pytest.mark.parametrize(
    argnames=("version", "action_error", "raised"),
    argvalues=[
        pytest.param("8.4.0", FAILED, ClusterActionFailedError, id="failed_and_nothing_changed"),
        pytest.param("8.6.2", FAILED, UpdateOutcomeUnclearError, id="failed_after_the_version_changed"),
        pytest.param("8.4.0", None, ValuesNotHeldError, id="ended_without_the_new_version"),
        pytest.param("8.4.0", REFUSED, UpdateOutcomeUnclearError, id="the_action_could_not_be_read"),
    ],
)
def test_an_upgrade_that_did_not_end_well_keeps_no_result(
    version: str,
    action_error: RedisEnterpriseServicesError | None,
    raised: type[RedisEnterpriseServicesError],
) -> None:
    kept: list[UpgradedVersion] = []

    with pytest.raises(expected_exception=raised):
        step_ending_on(version=version, action_error=action_error).execute(
            step_input=STEP_INPUT, keep_result=lambda result: kept.append(result)
        )

    assert kept == []


@pytest.mark.parametrize(
    argnames=("version", "found"),
    argvalues=[
        pytest.param("8.6.2", UpgradedVersion(version="8.6"), id="the_upgrade_happened"),
        pytest.param("8.4.0", None, id="the_upgrade_did_not_happen"),
    ],
)
def test_an_unknown_outcome_is_decided_by_the_version_on_the_cluster(
    version: str, found: UpgradedVersion | None
) -> None:
    kept: list[UpgradedVersion] = []

    outcome: UpgradedVersion | None = step_ending_on(version=version).find_outcome(
        step_input=STEP_INPUT, kept_result=None, keep_result_if_none_kept=lambda result: kept.append(result)
    )

    assert outcome == found


def test_a_database_that_took_the_upgrade_is_not_upgraded_again() -> None:
    with pytest.raises(expected_exception=UpdateUnconfirmedError):
        step_ending_on(version="8.4.0", redis_version="8.6").find_outcome(
            step_input=STEP_INPUT, kept_result=None, keep_result_if_none_kept=lambda result: None
        )


def test_an_upgrade_accepted_without_an_action_is_not_a_clean_failure() -> None:
    with pytest.raises(expected_exception=UpdateOutcomeUnclearError):
        step_ending_on(version="8.4.0", action_uid=None).execute(
            step_input=STEP_INPUT, keep_result=lambda result: None
        )


@pytest.mark.parametrize(argnames="action_error", argvalues=[FAILED, None], ids=["failed", "ended"])
def test_a_database_left_moving_to_the_new_version_needs_a_person(
    action_error: ClusterActionFailedError | None,
) -> None:
    with pytest.raises(expected_exception=UpdateOutcomeUnclearError):
        step_ending_on(version="8.4.0", redis_version="8.6", action_error=action_error).execute(
            step_input=STEP_INPUT, keep_result=lambda result: None
        )


def test_a_known_failure_is_not_forgotten_when_the_database_does_not_become_active() -> None:
    timeout: DatabaseActivationTimeoutError = DatabaseActivationTimeoutError(message="not active")

    with pytest.raises(expected_exception=UpdateOutcomeUnclearError):
        step_ending_on(version="8.4.0", action_error=FAILED, activation_error=timeout).execute(
            step_input=STEP_INPUT, keep_result=lambda result: None
        )
