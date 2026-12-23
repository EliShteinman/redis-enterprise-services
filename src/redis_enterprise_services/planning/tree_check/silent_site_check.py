from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.config.service.saga_settings import RetrySettings
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import (
    ClusterRejectedRequestError,
    UnreadableClusterResponseError,
)
from redis_enterprise_services.exceptions.cluster_client import (
    ClusterClientConnectionFailedError,
    ClusterClientRejectedResponseError,
    ClusterClientTimeoutError,
)
from redis_enterprise_services.exceptions.planning import SiteStillAnswersError
from redis_enterprise_services.timing.paced_attempts import paced_attempts
from redis_enterprise_services.timing.sleep import Sleep

CLUSTER_DID_NOT_ANSWER: tuple[type[RedisEnterpriseServicesError], ...] = (
    ClusterClientConnectionFailedError,
    ClusterClientTimeoutError,
)
CLUSTER_ANSWERED_WITH_AN_ERROR: tuple[type[RedisEnterpriseServicesError], ...] = (
    ClusterRejectedRequestError,
    ClusterClientRejectedResponseError,
    UnreadableClusterResponseError,
)


class SilentSiteCheck:
    def __init__(self, *, crdbs: CrdbRepositoryOpener, retry: RetrySettings, sleep: Sleep) -> None:
        self._crdbs: CrdbRepositoryOpener = crdbs
        self._retry: RetrySettings = retry
        self._sleep: Sleep = sleep

    def ensure_silent(self, *, address: ClusterAddress, guid: str) -> None:
        for _attempt in paced_attempts(retry=self._retry, sleep=self._sleep):
            if self._answers(address=address, guid=guid):
                raise SiteStillAnswersError(
                    message=f"{address.api_url} answers, so it is not removed by force: "
                    "the regular removal fits it"
                )

    def _answers(self, *, address: ClusterAddress, guid: str) -> bool:
        try:
            self._crdbs.open(address=address).read(guid=guid)
        except CLUSTER_DID_NOT_ANSWER:
            return False
        except CLUSTER_ANSWERED_WITH_AN_ERROR:
            return True
        return True
