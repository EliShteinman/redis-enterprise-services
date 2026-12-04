from http import HTTPMethod
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.consts.cluster_client import (
    CLUSTER_AUTHORIZATION_HEADER,
    CLUSTER_METHOD_HEADER,
    CLUSTER_STATE_ID_HEADER,
    CLUSTER_URL_HEADER,
    CONTENT_TYPE_HEADER,
    CRDB_TASK_ID_HEADER,
    NETWORK_HEADER,
    REQUEST_CONTENT_TYPE,
    RESULT_TTL_HEADER,
)


class ClusterClientRequestHeaders(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    network: str = Field(serialization_alias=NETWORK_HEADER)
    cluster_method: HTTPMethod = Field(serialization_alias=CLUSTER_METHOD_HEADER)
    cluster_url: str = Field(serialization_alias=CLUSTER_URL_HEADER)
    cluster_authorization: str = Field(serialization_alias=CLUSTER_AUTHORIZATION_HEADER)
    content_type: str = Field(default=REQUEST_CONTENT_TYPE, serialization_alias=CONTENT_TYPE_HEADER)
    cluster_state_id: int | None = Field(default=None, serialization_alias=CLUSTER_STATE_ID_HEADER)
    crdb_task_id: str | None = Field(default=None, serialization_alias=CRDB_TASK_ID_HEADER)
    result_ttl_seconds: int | None = Field(default=None, serialization_alias=RESULT_TTL_HEADER)
