import re
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, PositiveInt

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config


class NameLimit(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    pattern: re.Pattern[str]
    max_length: PositiveInt


class RedisNamesSettings(TopicSettings):
    section: ClassVar[str] = "redis_names"
    model_config = topic_config(section=section)

    database: NameLimit
    user: NameLimit
    acl_and_role: NameLimit
