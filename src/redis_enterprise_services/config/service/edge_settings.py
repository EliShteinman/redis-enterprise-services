from datetime import timedelta
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.config.field_types import PositiveDuration
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.urls.url_format import RelayUrl


class RelayHeaders(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    network: str = "x-network"
    cluster_method: str = "x-edge-method"
    cluster_url: str = "x-edge-url"
    cluster_authorization: str = "x-target-authorization"
    content_type: str = "x-target-content-type"
    cluster_state_id: str = "x-target-cluster-state-id"
    crdb_task_id: str = "x-target-x-task-id"
    result_ttl: str = "x-target-x-result-ttl"
    edge_error_code: str = "x-edge-error"
    cluster_status_code: str = "x-edge-target-status"
    returned_cluster_state_id: str = "cluster-state-id"


class RelayErrorCodes(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    invalid_request: str = "invalid_request"
    unauthorized: str = "unauthorized"
    connection_failed: str = "connection_failed"
    response_rejected: str = "response_rejected"


class EdgeSettings(TopicSettings):
    section: ClassVar[str] = "edge"
    model_config = topic_config(section=section)

    url: RelayUrl
    connect_timeout: PositiveDuration = timedelta(seconds=5)
    request_timeout: PositiveDuration = timedelta(seconds=35)
    request_content_type: str = "application/json"
    headers: RelayHeaders = Field(default_factory=RelayHeaders)
    error_codes: RelayErrorCodes = Field(default_factory=RelayErrorCodes)
