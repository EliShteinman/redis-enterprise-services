from datetime import timedelta
from http import HTTPMethod
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials


class ClusterCall(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    method: HTTPMethod
    path: str
    query_string: str | None = None
    body: JsonValue | None = None
    cluster_state_id: int | None = None
    crdb_task_id: str | None = None
    result_ttl: timedelta | None = None


class ClusterRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    method: HTTPMethod
    url: str
    credentials: ClusterCredentials
    body: JsonValue | None = None
    cluster_state_id: int | None = None
    crdb_task_id: str | None = None
    result_ttl: timedelta | None = None


class ClusterResponse(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    status_code: int
    body: JsonValue | None
    cluster_state_id: int | None
