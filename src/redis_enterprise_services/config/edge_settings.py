from typing import ClassVar

from pydantic import PositiveFloat

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.urls import RelayUrl


class EdgeSettings(TopicSettings):
    section: ClassVar[str] = "edge"
    model_config = topic_config(section=section)

    url: RelayUrl
    connect_timeout_seconds: PositiveFloat
    request_timeout_seconds: PositiveFloat
