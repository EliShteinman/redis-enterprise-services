from typing import ClassVar

from redis_enterprise_services.config.field_types import Port
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config


class ServerSettings(TopicSettings):
    section: ClassVar[str] = "server"
    model_config = topic_config(section=section)

    host: str = "0.0.0.0"
    port: Port = 8080
