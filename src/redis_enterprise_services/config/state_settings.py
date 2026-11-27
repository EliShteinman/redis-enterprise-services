from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, NonNegativeFloat, PositiveFloat, PositiveInt

from redis_enterprise_services.config.field_types import RedisConnectionUrl
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config


class LockSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wait_timeout_seconds: NonNegativeFloat
    poll_interval_seconds: PositiveFloat


class StateSettings(TopicSettings):
    section: ClassVar[str] = "state"
    model_config = topic_config(section=section)

    url: RedisConnectionUrl
    key_prefix: str = Field(min_length=1)
    socket_timeout_seconds: PositiveFloat
    finished_ttl_seconds: PositiveInt
    lock: LockSettings
