from typing import Protocol

from redis_enterprise_services.cluster.models import ClusterAddress


class ResourceUpdateWaiter(Protocol):
    def wait_for_pending_update(self, *, cluster: ClusterAddress, action_uid: str | None) -> None: ...
