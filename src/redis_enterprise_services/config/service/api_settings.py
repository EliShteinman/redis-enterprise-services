from typing import ClassVar

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config


class ApiSettings(TopicSettings):
    section: ClassVar[str] = "api"
    model_config = topic_config(section=section)

    liveness_path: str = "/health"
