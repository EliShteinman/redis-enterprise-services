from datetime import timedelta
from unittest.mock import MagicMock, create_autospec

import pytest
from tests.unit.steps.crdb.conftest import crdbs_returning

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.config.service.saga_settings import RetrySettings
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import (
    ClusterRejectedRequestError,
    UnreadableClusterResponseError,
)
from redis_enterprise_services.exceptions.cluster_client import (
    ClusterClientConnectionFailedError,
    ClusterClientOutcomeUnknownError,
    ClusterClientRejectedResponseError,
    ClusterClientTimeoutError,
    ClusterClientUnreachableError,
)
from redis_enterprise_services.exceptions.planning import SiteStillAnswersError
from redis_enterprise_services.planning.tree_check.silent_site_check import SilentSiteCheck

ADDRESS: ClusterAddress = ClusterAddress(network="net-a", api_url="https://cluster-b.net-a:9443")
TIMED_OUT: ClusterClientTimeoutError = ClusterClientTimeoutError(message="m")
NO_CONNECTION: ClusterClientConnectionFailedError = ClusterClientConnectionFailedError(message="m")
CRDB: Crdb = Crdb.model_validate(
    obj={"guid": "g", "name": "orders", "default_db_config": {}, "instances": []}
)


def check(*reads: Crdb | RedisEnterpriseServicesError) -> int:
    repository: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
    repository.read.side_effect = list(reads)
    SilentSiteCheck(
        crdbs=crdbs_returning(repository),
        retry=RetrySettings(attempts=2, backoff_step=timedelta(seconds=1)),
        sleep=lambda duration: None,
    ).ensure_silent(address=ADDRESS, guid="g")
    return repository.read.call_count


def test_a_site_that_answers_no_attempt_is_silent() -> None:
    assert check(TIMED_OUT, NO_CONNECTION) == 2


@pytest.mark.parametrize(
    argnames="answer",
    argvalues=[
        pytest.param(CRDB, id="the-crdb"),
        pytest.param(
            ClusterRejectedRequestError(message="m", cluster_status_code=503, cluster_error_code=None),
            id="an-error",
        ),
        pytest.param(
            ClusterClientRejectedResponseError(message="m", cluster_status_code=200), id="a-blocked-answer"
        ),
        pytest.param(UnreadableClusterResponseError(message="m"), id="an-unreadable-answer"),
    ],
)
def test_a_site_that_answers_a_later_attempt_is_refused(answer: Crdb | RedisEnterpriseServicesError) -> None:
    with pytest.raises(expected_exception=SiteStillAnswersError):
        check(TIMED_OUT, answer)


@pytest.mark.parametrize(
    argnames="error",
    argvalues=[
        pytest.param(ClusterClientUnreachableError(message="m"), id="the-cluster-client-is-down"),
        pytest.param(ClusterClientOutcomeUnknownError(message="m"), id="the-cluster-client-did-not-answer"),
    ],
)
def test_a_cluster_client_that_does_not_answer_does_not_make_the_site_silent(
    error: RedisEnterpriseServicesError,
) -> None:
    with pytest.raises(expected_exception=type(error)):
        check(TIMED_OUT, error)
