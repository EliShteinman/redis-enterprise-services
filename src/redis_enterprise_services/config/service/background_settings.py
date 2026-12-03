from typing import ClassVar

from pydantic import PositiveInt

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config


class BackgroundSettings(TopicSettings):
    section: ClassVar[str] = "background"
    model_config = topic_config(section=section)

    max_workers: PositiveInt = 4
