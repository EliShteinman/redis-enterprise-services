from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.config.field_types import PositiveDuration
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.urls import RelayUrl


class RelayHeaders(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    network: str
    cluster_method: str
    cluster_url: str
    cluster_authorization: str
    content_type: str
    cluster_state_id: str
    crdb_task_id: str
    result_ttl: str
    edge_error_code: str
    cluster_status_code: str
    returned_cluster_state_id: str


class RelayErrorCodes(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    invalid_request: str
    unauthorized: str
    connection_failed: str
    response_rejected: str


class EdgeSettings(TopicSettings):
    section: ClassVar[str] = "edge"
    model_config = topic_config(section=section)

    url: RelayUrl
    connect_timeout: PositiveDuration
    request_timeout: PositiveDuration
    request_content_type: str
    headers: RelayHeaders
    error_codes: RelayErrorCodes
