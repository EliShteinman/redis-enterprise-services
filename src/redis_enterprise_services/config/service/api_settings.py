from typing import ClassVar

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.urls.url_format import HeaderBaseUrl


class ApiSettings(TopicSettings):
    section: ClassVar[str] = "api"
    model_config = topic_config(section=section)

    liveness_path: str = "/health"
    public_url: HeaderBaseUrl | None = None
