from typing import Protocol

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot


class DatabaseActivationWaiter(Protocol):
    def wait_until_active(self, *, cluster: ClusterAddress, uid: int) -> DatabaseFieldsSnapshot: ...
