from typing import ClassVar, Self

from pydantic import BaseModel, ConfigDict, PositiveInt, model_validator

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.redis_name_limits import REDIS_DATABASE_NAME


class DatabaseNameRules(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_length: PositiveInt

    @model_validator(mode="after")
    def reject_a_limit_redis_does_not_allow(self) -> Self:
        if self.max_length > REDIS_DATABASE_NAME.max_length:
            raise ValueError(
                f"max_length {self.max_length} is above the Redis limit of {REDIS_DATABASE_NAME.max_length}"
            )
        return self


class NamingSettings(TopicSettings):
    section: ClassVar[str] = "naming"
    model_config = topic_config(section=section)

    database: DatabaseNameRules
