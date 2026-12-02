import contextlib
from unittest.mock import MagicMock, create_autospec

import pytest

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.composition.resource_kinds import ResourceKinds
from redis_enterprise_services.databases.polling_database_waiter import PollingDatabaseWaiter
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource, DeletionStarted
from redis_enterprise_services.exceptions.cluster import (
    ClusterRejectedRequestError,
    DatabaseDeletionTimeoutError,
)
from redis_enterprise_services.resources.models import DeletedResource, DeleteResourceInput
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.steps.cluster_resources import ClusterResourcesOpener
from redis_enterprise_services.steps.delete_database import DeleteDatabaseStep

ADDRESS: ClusterAddress = ClusterAddress(network="local", api_url="https://cluster.local:9443")
STEP_INPUT: DeleteResourceInput = DeleteResourceInput(cluster=ADDRESS, uid=7, name="orders")
GONE: DeletedResource = DeletedResource(uid=7, name="orders", already_gone=False)


def rejection(*, status: int, code: str) -> ClusterRejectedRequestError:
    return ClusterRejectedRequestError(message="m", cluster_status_code=status, cluster_error_code=code)


@pytest.fixture
def repository() -> MagicMock:
    return create_autospec(spec=RestResourceRepository, instance=True)


@pytest.fixture
def waiter() -> MagicMock:
    return create_autospec(spec=PollingDatabaseWaiter, instance=True)


def kept_by_execute(*, repository: MagicMock, waiter: MagicMock) -> list[DeletedResource]:
    clusters: MagicMock = create_autospec(spec=ClusterResourcesOpener, instance=True)
    clusters.open.return_value.of_kind.return_value = repository
    step: DeleteDatabaseStep = DeleteDatabaseStep(
        resource_kind=ResourceKinds(default_tags=[]).database, deletion_waiter=waiter, clusters=clusters
    )
    kept: list[DeletedResource] = []
    with contextlib.suppress(ClusterRejectedRequestError, DatabaseDeletionTimeoutError):
        step.execute(step_input=STEP_INPUT, keep_result=lambda result: kept.append(result))
    return kept


def test_the_result_is_kept_before_the_wait_because_the_database_is_already_going(
    repository: MagicMock, waiter: MagicMock
) -> None:
    repository.start_deletion.return_value = DeletionStarted(action_uid=None)
    waiter.wait_for_pending_deletion.side_effect = DatabaseDeletionTimeoutError(message="slow")

    assert kept_by_execute(repository=repository, waiter=waiter) == [GONE]


def test_a_database_that_answers_404_is_already_gone_and_nothing_is_awaited(
    repository: MagicMock, waiter: MagicMock
) -> None:
    repository.start_deletion.side_effect = rejection(status=404, code="db_not_found")

    assert (
        kept_by_execute(repository=repository, waiter=waiter),
        waiter.wait_for_pending_deletion.called,
    ) == (
        [DeletedResource(uid=7, name="orders", already_gone=True)],
        False,
    )


@pytest.mark.parametrize(argnames=("status", "kept"), argvalues=[("delete-pending", [GONE]), ("active", [])])
def test_a_busy_database_is_awaited_only_while_it_is_being_deleted(
    repository: MagicMock, waiter: MagicMock, status: str, kept: list[DeletedResource]
) -> None:
    repository.start_deletion.side_effect = rejection(status=409, code="db_busy")
    repository.read_created.return_value = CreatedResource(
        uid=7, name="orders", action_uid=None, fields={"status": status}
    )

    assert kept_by_execute(repository=repository, waiter=waiter) == kept
