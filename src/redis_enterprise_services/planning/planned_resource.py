from typing import ClassVar, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, model_validator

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

    @model_validator(mode="after")
    def reject_two_uid_sources(self) -> Self:
        if self.uid is not None and self.uid_step_key is not None:
            raise ValueError("a planned resource has a known uid or a step that creates it, not both")
        return self
