from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.config.field_types import Duration, PositiveDuration, RedisConnectionUrl
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config


class LockSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wait_timeout: Duration
    poll_interval: PositiveDuration


class StateKeyTemplates(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    saga_record: str
    operation: str
    heartbeat: str
    open_trace_ids: str
    lock: str
    held_locks: str


class LockKeyTemplates(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    database: str
    user: str


class StateSettings(TopicSettings):
    section: ClassVar[str] = "state"
    model_config = topic_config(section=section)

    url: RedisConnectionUrl
    key_prefix: str = Field(min_length=1)
    keys: StateKeyTemplates
    lock_keys: LockKeyTemplates
    socket_timeout: PositiveDuration
    finished_ttl: PositiveDuration
    lock: LockSettings
