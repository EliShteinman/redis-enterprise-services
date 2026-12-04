from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.resources.models import DeleteResourceInput


class PlannedDeletion(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    step_key: str
    resource_type: ClusterResourceKind
    deletion: DeleteResourceInput
