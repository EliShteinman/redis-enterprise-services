from operator import is_not_none
from typing import ClassVar, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, model_validator

from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.resources.models import DeleteResourceInput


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
        if is_not_none(self.uid) and self.uid_step_key:
            raise ValueError("a planned resource has a known uid or a step that creates it, not both")
        return self


class PlannedDeletion(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    step_key: str
    resource_type: ClusterResourceKind
    deletion: DeleteResourceInput

    @property
    def planned_resource(self) -> PlannedResource:
        return PlannedResource(
            step_key=self.step_key,
            cluster_url=self.deletion.cluster.api_url,
            resource_type=self.resource_type,
            name=self.deletion.name,
            uid=self.deletion.uid,
        )


def planned_resources_of(*, deletions: list[PlannedDeletion]) -> list[PlannedResource]:
    return [deletion.planned_resource for deletion in deletions]
