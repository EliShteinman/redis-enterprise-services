from datetime import timedelta
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, PositiveInt

from redis_enterprise_services.config.field_types import Duration
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config


class RetrySettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attempts: PositiveInt
    backoff_step: Duration = timedelta(seconds=2)


class StepRetrySettings(RetrySettings):
    attempts: PositiveInt = 3


class CompensationRetrySettings(RetrySettings):
    attempts: PositiveInt = 5


class SagaSettings(TopicSettings):
    section: ClassVar[str] = "saga"
    model_config = topic_config(section=section)

    step_retry: StepRetrySettings = Field(default_factory=StepRetrySettings)
    compensation_retry: CompensationRetrySettings = Field(default_factory=CompensationRetrySettings)
