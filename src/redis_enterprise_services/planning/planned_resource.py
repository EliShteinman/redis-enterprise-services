from typing import ClassVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.enums.cluster import ClusterResourceKind


class PlannedResource(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    step_key: str
    cluster_url: str
    resource_type: ClusterResourceKind
    name: str
    uid: int | None = None
    uid_step_key: str | None = None
    crdb_guid: UUID | None = None
    new_acl_rule: str | None = None
