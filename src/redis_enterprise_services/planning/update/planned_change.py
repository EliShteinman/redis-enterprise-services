from typing import ClassVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster


class PlannedChange(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    step_key: str
    cluster: ConfiguredCluster
    resource_type: ClusterResourceKind
    name: str
    uid: int | None
    new_acl_rule: str | None = None
    crdb_guid: UUID | None = None
