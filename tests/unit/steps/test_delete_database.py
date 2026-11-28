from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import SecretStr

from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.configured_cluster import ClusterCredentials
from redis_enterprise_services.databases.polling_database_waiter import PollingDatabaseWaiter
from redis_enterprise_services.exceptions.cluster import (
    ClusterRejectedRequestError,
    DatabaseDeletionTimeoutError,
)
from redis_enterprise_services.resources.models import DeletedResource, DeleteResourceInput, DeletionStarted
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.steps.delete_database import DeleteDatabaseStep

ADDRESS: ClusterAddress = ClusterAddress(network="local", api_url="https://cluster.local:9443")
STEP_INPUT: DeleteResourceInput = DeleteResourceInput(cluster=ADDRESS, uid=7, name="orders")


def step_with(*, repository: MagicMock, waiter: MagicMock) -> DeleteDatabaseStep:
    return DeleteDatabaseStep(
        repository=repository,
        deletion_waiter=waiter,
        target_resolver=ClusterTargetResolver(
            credentials_by_api_url={
                ADDRESS.api_url: ClusterCredentials(username="a", password=SecretStr("s"))
            }
        ),
    )


def test_the_result_is_kept_before_the_wait_because_the_database_is_already_going() -> None:
    repository: MagicMock = create_autospec(spec=RestResourceRepository, instance=True)
    repository.start_deletion.return_value = DeletionStarted(action_uid=None)
    waiter: MagicMock = create_autospec(spec=PollingDatabaseWaiter, instance=True)
    waiter.wait_for_pending_deletion.side_effect = DatabaseDeletionTimeoutError(message="slow")
    kept: list[DeletedResource] = []

    with pytest.raises(expected_exception=DatabaseDeletionTimeoutError):
        step_with(repository=repository, waiter=waiter).execute(
            step_input=STEP_INPUT, keep_result=lambda result: kept.append(result)
        )

    assert kept == [DeletedResource(uid=7, name="orders", already_gone=False)]


def test_a_database_that_answers_404_is_already_gone_and_nothing_is_awaited() -> None:
    repository: MagicMock = create_autospec(spec=RestResourceRepository, instance=True)
    repository.start_deletion.side_effect = ClusterRejectedRequestError(
        message="m", cluster_status_code=404, cluster_error_code="db_not_found"
    )
    waiter: MagicMock = create_autospec(spec=PollingDatabaseWaiter, instance=True)
    kept: list[DeletedResource] = []

    step_with(repository=repository, waiter=waiter).execute(
        step_input=STEP_INPUT, keep_result=lambda result: kept.append(result)
    )

    assert (kept, waiter.wait_for_pending_deletion.call_args_list) == (
        [DeletedResource(uid=7, name="orders", already_gone=True)],
        [],
    )
