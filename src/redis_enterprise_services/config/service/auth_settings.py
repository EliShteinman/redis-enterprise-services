from typing import ClassVar

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.models.non_empty import NonEmptySecret


class AuthSettings(TopicSettings):
    section: ClassVar[str] = "auth"
    model_config = topic_config(section=section)

    username: NonEmptySecret
    password: NonEmptySecret
