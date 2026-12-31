from redis_enterprise_services.cluster.cluster_connections import ClusterConnections
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.waiting.polling_action_waiter import PollingActionWaiter
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource
from redis_enterprise_services.resources.resource_completion_waiter import ResourceCompletionWaiter
from redis_enterprise_services.resources.resource_update_waiter import ResourceUpdateWaiter


class ActionCompletionWaiter(ResourceCompletionWaiter, ResourceUpdateWaiter):
    def __init__(self, *, action_waiter: PollingActionWaiter, connections: ClusterConnections) -> None:
        self._action_waiter: PollingActionWaiter = action_waiter
        self._connections: ClusterConnections = connections

    def wait_for_pending_creation(self, *, cluster: ClusterAddress, resource: CreatedResource) -> None:
        self._wait_for_action(cluster=cluster, action_uid=resource.action_uid)

    def wait_for_pending_deletion(self, *, cluster: ClusterAddress, uid: int, action_uid: str | None) -> None:
        self._wait_for_action(cluster=cluster, action_uid=action_uid)

    def wait_for_pending_update(self, *, cluster: ClusterAddress, action_uid: str | None) -> None:
        self._wait_for_action(cluster=cluster, action_uid=action_uid)

    def _wait_for_action(self, *, cluster: ClusterAddress, action_uid: str | None) -> None:
        self._action_waiter.wait_until_completed(
            connection=self._connections.open(address=cluster), action_uid=action_uid
        )
