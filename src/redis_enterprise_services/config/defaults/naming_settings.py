from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, PositiveInt

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.consts.redis_names import DATABASE_NAME_LIMIT


class DatabaseNameRules(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_length: PositiveInt = Field(default=20, le=DATABASE_NAME_LIMIT.max_length)


class NamingSettings(TopicSettings):
    section: ClassVar[str] = "naming"
    model_config = topic_config(section=section)

    database: DatabaseNameRules = Field(default_factory=DatabaseNameRules)
