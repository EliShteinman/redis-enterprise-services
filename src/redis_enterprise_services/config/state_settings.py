from datetime import timedelta
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.config.field_types import Duration, PositiveDuration, RedisConnectionUrl
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config


class LockSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wait_timeout: Duration = timedelta(seconds=30)
    poll_interval: PositiveDuration = timedelta(seconds=1)


class StateKeyTemplates(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    saga_record: str = "saga:{saga_id}"
    operation: str = "operation:{trace_id}"
    heartbeat: str = "heartbeat:{trace_id}"
    open_trace_ids: str = "operations:open"
    lock: str = "lock:{lock_key}"
    held_locks: str = "locks:{owner}"


class LockKeyTemplates(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    database: str = "{api_url}/database/{name}"
    user: str = "{api_url}/user/{name}"


class StateSettings(TopicSettings):
    section: ClassVar[str] = "state"
    model_config = topic_config(section=section)

    url: RedisConnectionUrl
    key_prefix: str = Field(min_length=1)
    keys: StateKeyTemplates = Field(default_factory=StateKeyTemplates)
    lock_keys: LockKeyTemplates = Field(default_factory=LockKeyTemplates)
    socket_timeout: PositiveDuration = timedelta(seconds=5)
    finished_ttl: PositiveDuration = timedelta(days=7)
    lock: LockSettings = Field(default_factory=LockSettings)
