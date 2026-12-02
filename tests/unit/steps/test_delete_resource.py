from unittest.mock import MagicMock, create_autospec

import pytest

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.consts.resource_apis import USER_API
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource, DeletionStarted
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError
from redis_enterprise_services.resources.creation_body_builder import spec_creation_body
from redis_enterprise_services.resources.models import DeletedResource, DeleteResourceInput, NewUser
from redis_enterprise_services.resources.resource_completion_waiter import ResourceCompletionWaiter
from redis_enterprise_services.resources.resource_kind import ResourceKind
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.steps.cluster_resources import ClusterResourcesOpener
from redis_enterprise_services.steps.delete_resource import DeleteResourceStep

ADDRESS: ClusterAddress = ClusterAddress(network="local", api_url="https://cluster.local:9443")
STEP_INPUT: DeleteResourceInput = DeleteResourceInput(cluster=ADDRESS, uid=6, name="app-user")
NOT_FOUND: ClusterRejectedRequestError = ClusterRejectedRequestError(
    message="m", cluster_status_code=404, cluster_error_code="user_not_exist"
)


@pytest.fixture
def repository() -> MagicMock:
    return create_autospec(spec=RestResourceRepository, instance=True)


@pytest.fixture
def waiter() -> MagicMock:
    return create_autospec(spec=ResourceCompletionWaiter, instance=True)


@pytest.fixture
def clusters(repository: MagicMock) -> MagicMock:
    clusters: MagicMock = create_autospec(spec=ClusterResourcesOpener, instance=True)
    clusters.open.return_value.of_kind.return_value = repository
    return clusters


@pytest.fixture
def step(clusters: MagicMock, waiter: MagicMock) -> DeleteResourceStep[NewUser]:
    return DeleteResourceStep(
        resource_kind=ResourceKind(api=USER_API, build_body=spec_creation_body),
        completion_waiter=waiter,
        clusters=clusters,
    )


def executed(step: DeleteResourceStep[NewUser]) -> list[DeletedResource]:
    kept: list[DeletedResource] = []
    step.execute(step_input=STEP_INPUT, keep_result=lambda result: kept.append(result))
    return kept


def test_a_deletion_is_kept_after_its_action_completed(
    step: DeleteResourceStep[NewUser], repository: MagicMock, waiter: MagicMock
) -> None:
    repository.start_deletion.return_value = DeletionStarted(action_uid="a1")

    assert (executed(step), waiter.wait_for_pending_deletion.call_args.kwargs["action_uid"]) == (
        [DeletedResource(uid=6, name="app-user", already_gone=False)],
        "a1",
    )


def test_a_resource_that_answers_404_is_already_gone(
    step: DeleteResourceStep[NewUser], repository: MagicMock
) -> None:
    repository.start_deletion.side_effect = NOT_FOUND

    assert executed(step) == [DeletedResource(uid=6, name="app-user", already_gone=True)]


@pytest.mark.parametrize(argnames=("read", "found"), argvalues=[(NOT_FOUND, True), (None, False)])
def test_an_unknown_outcome_is_done_only_when_the_resource_is_gone(
    step: DeleteResourceStep[NewUser], repository: MagicMock, read: Exception | None, found: bool
) -> None:
    if read is None:
        repository.read_created.return_value = CreatedResource(
            uid=6, name="app-user", action_uid=None, fields={}
        )
    else:
        repository.read_created.side_effect = read

    outcome: DeletedResource | None = step.find_outcome(
        step_input=STEP_INPUT, kept_result=None, keep_result_if_none_kept=lambda result: None
    )

    assert (outcome is not None) == found
