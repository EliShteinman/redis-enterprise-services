from datetime import timedelta
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.config.field_types import Duration, PositiveDuration, RedisConnectionUrl
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.models.non_empty import NonEmptyStr


class LockSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wait_timeout: Duration = timedelta(seconds=30)
    poll_interval: PositiveDuration = timedelta(seconds=1)


class StateSettings(TopicSettings):
    section: ClassVar[str] = "state"
    model_config = topic_config(section=section)

    url: RedisConnectionUrl
    key_prefix: NonEmptyStr
    socket_timeout: PositiveDuration = timedelta(seconds=5)
    finished_ttl: PositiveDuration = timedelta(days=7)
    lock: LockSettings = Field(default_factory=LockSettings)
