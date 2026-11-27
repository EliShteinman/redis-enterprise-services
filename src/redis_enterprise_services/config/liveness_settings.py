from typing import ClassVar

from pydantic import PositiveFloat, PositiveInt

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config


class LivenessSettings(TopicSettings):
    section: ClassVar[str] = "liveness"
    model_config = topic_config(section=section)

    heartbeat_interval_seconds: PositiveFloat
    heartbeat_ttl_seconds: PositiveInt
    abandoned_sweep_interval_seconds: PositiveFloat
