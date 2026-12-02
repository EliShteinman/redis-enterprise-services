from typing import Protocol

from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource


class ResourceCompletionWaiter(Protocol):
    def wait_for_pending_creation(
        self, *, connection: ClusterConnection, resource: CreatedResource
    ) -> None: ...

    def wait_for_pending_deletion(
        self, *, connection: ClusterConnection, uid: int, action_uid: str | None
    ) -> None: ...
