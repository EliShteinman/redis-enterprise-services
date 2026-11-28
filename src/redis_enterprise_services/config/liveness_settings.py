from datetime import timedelta
from typing import ClassVar

from redis_enterprise_services.config.field_types import PositiveDuration
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config


class LivenessSettings(TopicSettings):
    section: ClassVar[str] = "liveness"
    model_config = topic_config(section=section)

    heartbeat_interval: PositiveDuration = timedelta(seconds=10)
    heartbeat_ttl: PositiveDuration = timedelta(seconds=60)
    abandoned_sweep_interval: PositiveDuration = timedelta(seconds=60)
