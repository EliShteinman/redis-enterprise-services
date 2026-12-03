from typing import Protocol

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource


class ResourceCompletionWaiter(Protocol):
    def wait_for_pending_creation(self, *, cluster: ClusterAddress, resource: CreatedResource) -> None: ...

    def wait_for_pending_deletion(
        self, *, cluster: ClusterAddress, uid: int, action_uid: str | None
    ) -> None: ...
