from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, PositiveInt

from redis_enterprise_services.config.redis_api.redis_names_settings import RedisNamesSettings
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config


class DatabaseNameRules(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_length: PositiveInt = 20


class NamingSettings(TopicSettings):
    section: ClassVar[str] = "naming"
    model_config = topic_config(section=section)

    database: DatabaseNameRules = Field(default_factory=DatabaseNameRules)


def reject_a_name_limit_redis_does_not_allow(
    *, naming: NamingSettings, redis_names: RedisNamesSettings
) -> None:
    redis_limit: int = redis_names.database.max_length
    if naming.database.max_length > redis_limit:
        raise ValueError(
            f"naming.database.max_length {naming.database.max_length} "
            f"is above the Redis limit of {redis_limit}"
        )
