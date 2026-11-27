from typing import ClassVar

from redis_enterprise_services.config.field_types import PositiveDuration
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config


class LivenessSettings(TopicSettings):
    section: ClassVar[str] = "liveness"
    model_config = topic_config(section=section)

    heartbeat_interval: PositiveDuration
    heartbeat_ttl: PositiveDuration
    abandoned_sweep_interval: PositiveDuration
