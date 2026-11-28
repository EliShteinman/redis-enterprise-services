from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, PositiveInt

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config


class DatabaseNameRules(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_length: PositiveInt = 20


class NamingSettings(TopicSettings):
    section: ClassVar[str] = "naming"
    model_config = topic_config(section=section)

    database: DatabaseNameRules = Field(default_factory=DatabaseNameRules)
