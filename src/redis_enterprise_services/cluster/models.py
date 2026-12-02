from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials


class ClusterAddress(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    network: str
    api_url: str


class ClusterTarget(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    address: ClusterAddress
    credentials: ClusterCredentials


class SuccessfulClusterResponse(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    body: JsonValue | None
    cluster_state_id: int | None
