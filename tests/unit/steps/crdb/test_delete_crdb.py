from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import SecretStr

from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.configured_cluster import ClusterCredentials
from redis_enterprise_services.crdbs.crdb_deletion import CrdbDeletion
from redis_enterprise_services.steps.crdb.delete_crdb import DeleteCrdbInput, DeleteCrdbStep, DeletedCrdb

ADDRESS: ClusterAddress = ClusterAddress(network="net-a", api_url="https://cluster-a:9443")
STEP_INPUT: DeleteCrdbInput = DeleteCrdbInput(
    coordinator=ADDRESS, guid="d71cefce-4e31-41fd-b654-37cbb2f39a01", name="orders", task_id="t1"
)


@pytest.fixture
def deletion() -> MagicMock:
    return create_autospec(spec=CrdbDeletion, instance=True)


@pytest.fixture
def step(deletion: MagicMock) -> DeleteCrdbStep:
    return DeleteCrdbStep(
        crdb_deletion=deletion,
        target_resolver=ClusterTargetResolver(
            credentials_by_api_url={
                ADDRESS.api_url: ClusterCredentials(username="a", password=SecretStr("s"))
            }
        ),
    )


@pytest.mark.parametrize(argnames="already_gone", argvalues=[True, False])
def test_the_kept_result_says_whether_the_crdb_was_already_gone(
    step: DeleteCrdbStep, deletion: MagicMock, already_gone: bool
) -> None:
    deletion.delete.return_value = already_gone
    kept: list[DeletedCrdb] = []

    step.execute(step_input=STEP_INPUT, keep_result=lambda result: kept.append(result))

    assert [result.already_gone for result in kept] == [already_gone]


@pytest.mark.parametrize(argnames=("gone", "found"), argvalues=[(True, True), (False, False)])
def test_an_unknown_outcome_is_done_only_when_the_crdb_is_gone(
    step: DeleteCrdbStep, deletion: MagicMock, gone: bool, found: bool
) -> None:
    deletion.is_gone.return_value = gone

    outcome: DeletedCrdb | None = step.find_outcome(
        step_input=STEP_INPUT, kept_result=None, keep_result_if_none_kept=lambda result: None
    )

    assert (outcome is not None) == found
