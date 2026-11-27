from typing import ClassVar

from pydantic import BaseModel, ConfigDict, NonNegativeFloat, PositiveInt

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config


class RetrySettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attempts: PositiveInt
    backoff_step_seconds: NonNegativeFloat


class SagaSettings(TopicSettings):
    section: ClassVar[str] = "saga"
    model_config = topic_config(section=section)

    step_retry: RetrySettings
    compensation_retry: RetrySettings
