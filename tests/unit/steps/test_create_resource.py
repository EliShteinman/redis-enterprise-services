from unittest.mock import MagicMock, create_autospec

import pytest

from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.consts.resource_apis import USER_API
from redis_enterprise_services.dtos.cluster.cluster_objects import (
    CreatedResource,
    DeletionStarted,
    NamedResource,
)
from redis_enterprise_services.exceptions.cluster import (
    ClusterActionFailedError,
    ClusterActionTimeoutError,
    ClusterRejectedRequestError,
    DuplicateResourceNameError,
    IncompleteClusterObjectError,
)
from redis_enterprise_services.resources.creation_body_builder import spec_creation_body
from redis_enterprise_services.resources.models import CreateResourceInput, NewUser
from redis_enterprise_services.resources.resource_completion_waiter import ResourceCompletionWaiter
from redis_enterprise_services.resources.resource_kind import ResourceKind
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.steps.cluster_resources import ClusterResourcesOpener
from redis_enterprise_services.steps.create_resource import CreateResourceStep

ADDRESS: ClusterAddress = ClusterAddress(network="local", api_url="https://cluster.local:9443")
CONNECTION: MagicMock = create_autospec(spec=ClusterConnection, instance=True)
SPEC: NewUser = NewUser(name="app-user", password="Aa1!password", role_uids=[5])
STEP_INPUT: CreateResourceInput[NewUser] = CreateResourceInput(cluster=ADDRESS, spec=SPEC)
CREATED: CreatedResource = CreatedResource(
    uid=6, name="app-user", action_uid="c7d4bccf", fields={"uid": 6, "name": "app-user", "role_uids": [5]}
)
READ_BACK: CreatedResource = CreatedResource(uid=6, name="app-user", action_uid=None, fields={"uid": 6})
DELETE_ACTION_UID: str = "e85d7b88"


def ignore_found(*, result: CreatedResource) -> None:
    pass


def unchanged(*, created: CreatedResource) -> CreatedResource:
    return created


@pytest.fixture
def repository() -> MagicMock:
    repository: MagicMock = create_autospec(spec=RestResourceRepository, instance=True)
    repository.start_creation.return_value = CREATED
    repository.read_created.return_value = READ_BACK
    repository.missing_fields.return_value = []
    repository.without_secrets.side_effect = unchanged
    repository.start_deletion.return_value = DeletionStarted(action_uid=DELETE_ACTION_UID)
    return repository


@pytest.fixture
def completion_waiter() -> MagicMock:
    return create_autospec(spec=ResourceCompletionWaiter, instance=True)


@pytest.fixture
def clusters(repository: MagicMock) -> MagicMock:
    clusters: MagicMock = create_autospec(spec=ClusterResourcesOpener, instance=True)
    clusters.open.return_value.connection = CONNECTION
    clusters.open.return_value.of_kind.return_value = repository
    return clusters


@pytest.fixture
def step(clusters: MagicMock, completion_waiter: MagicMock) -> CreateResourceStep[NewUser]:
    return CreateResourceStep(
        resource_kind=ResourceKind(api=USER_API, build_body=spec_creation_body),
        completion_waiter=completion_waiter,
        clusters=clusters,
    )


def test_execute_hands_the_created_resource_to_the_saga(step: CreateResourceStep[NewUser]) -> None:
    kept: list[CreatedResource] = []

    step.execute(step_input=STEP_INPUT, keep_result=lambda result: kept.append(result))

    assert kept == [CREATED]


def test_execute_waits_until_the_resource_is_created(
    completion_waiter: MagicMock, step: CreateResourceStep[NewUser]
) -> None:
    step.execute(step_input=STEP_INPUT, keep_result=lambda result: None)

    completion_waiter.wait_for_pending_creation.assert_called_once_with(
        connection=CONNECTION, resource=CREATED
    )


def test_the_saga_has_the_resource_even_when_waiting_for_it_fails(
    completion_waiter: MagicMock, step: CreateResourceStep[NewUser]
) -> None:
    completion_waiter.wait_for_pending_creation.side_effect = ClusterActionTimeoutError(
        message="action did not complete"
    )
    kept: list[CreatedResource] = []

    with pytest.raises(expected_exception=ClusterActionTimeoutError):
        step.execute(step_input=STEP_INPUT, keep_result=lambda result: kept.append(result))

    assert kept == [CREATED]


def test_compensate_deletes_the_given_resource(
    repository: MagicMock, step: CreateResourceStep[NewUser]
) -> None:
    step.compensate(step_input=STEP_INPUT, result=CREATED)

    repository.start_deletion.assert_called_once_with(uid=CREATED.uid)


def test_compensate_waits_until_the_resource_is_deleted(
    completion_waiter: MagicMock, step: CreateResourceStep[NewUser]
) -> None:
    step.compensate(step_input=STEP_INPUT, result=CREATED)

    completion_waiter.wait_for_pending_deletion.assert_called_once_with(
        connection=CONNECTION, uid=CREATED.uid, action_uid=DELETE_ACTION_UID
    )


def test_compensate_accepts_a_resource_that_is_already_gone(
    repository: MagicMock, completion_waiter: MagicMock, step: CreateResourceStep[NewUser]
) -> None:
    repository.start_deletion.side_effect = ClusterRejectedRequestError(
        message="cluster answered 404", cluster_status_code=404, cluster_error_code="user_not_exist"
    )

    step.compensate(step_input=STEP_INPUT, result=CREATED)

    completion_waiter.wait_for_pending_deletion.assert_not_called()


def test_compensate_raises_any_other_cluster_error(
    repository: MagicMock, step: CreateResourceStep[NewUser]
) -> None:
    repository.start_deletion.side_effect = ClusterRejectedRequestError(
        message="cluster answered 406", cluster_status_code=406, cluster_error_code="role_in_use"
    )

    with pytest.raises(expected_exception=ClusterRejectedRequestError):
        step.compensate(step_input=STEP_INPUT, result=CREATED)


def test_find_outcome_finds_the_resource_by_the_spec_name(
    repository: MagicMock, step: CreateResourceStep[NewUser]
) -> None:
    repository.find_by_name.return_value = [NamedResource(uid=6, name="app-user")]

    found: CreatedResource | None = step.find_outcome(
        step_input=STEP_INPUT, kept_result=None, keep_result_if_none_kept=ignore_found
    )

    assert found == READ_BACK


def test_find_outcome_keeps_the_resource_found_by_name_even_when_its_creation_failed(
    repository: MagicMock, completion_waiter: MagicMock, step: CreateResourceStep[NewUser]
) -> None:
    repository.find_by_name.return_value = [NamedResource(uid=6, name="app-user")]
    completion_waiter.wait_for_pending_creation.side_effect = ClusterActionFailedError(
        message="creation failed"
    )
    kept: list[CreatedResource] = []

    with pytest.raises(expected_exception=ClusterActionFailedError):
        step.find_outcome(
            step_input=STEP_INPUT,
            kept_result=None,
            keep_result_if_none_kept=lambda result: kept.append(result),
        )

    assert kept == [READ_BACK]


def test_find_outcome_returns_none_when_the_resource_does_not_exist(
    repository: MagicMock, step: CreateResourceStep[NewUser]
) -> None:
    repository.find_by_name.return_value = []

    assert (
        step.find_outcome(step_input=STEP_INPUT, kept_result=None, keep_result_if_none_kept=ignore_found)
        is None
    )


def test_find_outcome_refuses_more_than_one_resource_with_the_name(
    repository: MagicMock, step: CreateResourceStep[NewUser]
) -> None:
    repository.find_by_name.return_value = [
        NamedResource(uid=6, name="app-user"),
        NamedResource(uid=9, name="app-user"),
    ]

    with pytest.raises(expected_exception=DuplicateResourceNameError):
        step.find_outcome(step_input=STEP_INPUT, kept_result=None, keep_result_if_none_kept=ignore_found)


def test_find_outcome_trusts_what_was_kept_without_searching(
    repository: MagicMock, step: CreateResourceStep[NewUser]
) -> None:
    assert (
        step.find_outcome(step_input=STEP_INPUT, kept_result=CREATED, keep_result_if_none_kept=ignore_found)
        == CREATED
    )

    repository.find_by_name.assert_not_called()


def test_find_outcome_finds_nothing_when_the_kept_resource_is_gone(
    repository: MagicMock, step: CreateResourceStep[NewUser]
) -> None:
    repository.read_created.side_effect = ClusterRejectedRequestError(
        message="m", cluster_status_code=404, cluster_error_code="not_found"
    )

    assert (
        step.find_outcome(step_input=STEP_INPUT, kept_result=CREATED, keep_result_if_none_kept=ignore_found)
        is None
    )


def test_find_outcome_waits_until_the_kept_resource_is_created(
    completion_waiter: MagicMock, step: CreateResourceStep[NewUser]
) -> None:
    step.find_outcome(step_input=STEP_INPUT, kept_result=CREATED, keep_result_if_none_kept=ignore_found)

    completion_waiter.wait_for_pending_creation.assert_called_once_with(
        connection=CONNECTION, resource=CREATED
    )


def test_an_incomplete_created_object_fails_after_the_saga_has_its_uid(
    repository: MagicMock, step: CreateResourceStep[NewUser]
) -> None:
    repository.missing_fields.return_value = ["role_uids"]
    kept: list[CreatedResource] = []

    with pytest.raises(expected_exception=IncompleteClusterObjectError):
        step.execute(step_input=STEP_INPUT, keep_result=lambda result: kept.append(result))

    assert kept == [CREATED]


def test_find_outcome_also_rejects_an_incomplete_kept_object(
    repository: MagicMock, step: CreateResourceStep[NewUser]
) -> None:
    repository.missing_fields.return_value = ["role_uids"]

    with pytest.raises(expected_exception=IncompleteClusterObjectError):
        step.find_outcome(step_input=STEP_INPUT, kept_result=CREATED, keep_result_if_none_kept=ignore_found)


def test_find_outcome_checks_a_kept_object_against_a_fresh_read(
    repository: MagicMock, step: CreateResourceStep[NewUser]
) -> None:
    step.find_outcome(step_input=STEP_INPUT, kept_result=CREATED, keep_result_if_none_kept=ignore_found)

    repository.missing_fields.assert_called_once_with(spec=SPEC, created=READ_BACK)


def test_the_saga_keeps_the_object_without_its_secrets(
    repository: MagicMock, step: CreateResourceStep[NewUser]
) -> None:
    repository.without_secrets.side_effect = None
    repository.without_secrets.return_value = READ_BACK
    kept: list[CreatedResource] = []

    step.execute(step_input=STEP_INPUT, keep_result=lambda result: kept.append(result))

    assert kept == [READ_BACK]
