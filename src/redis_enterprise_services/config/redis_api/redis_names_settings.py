import re
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, PositiveInt

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config


class NameLimit(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    pattern: re.Pattern[str]
    max_length: PositiveInt


class DatabaseNameLimit(NameLimit):
    pattern: re.Pattern[str] = re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?$")
    max_length: PositiveInt = 64


class UserNameLimit(NameLimit):
    pattern: re.Pattern[str] = re.compile(r"^[ !#-%'-;=?-~]+$")
    max_length: PositiveInt = 255


class AclAndRoleNameLimit(NameLimit):
    pattern: re.Pattern[str] = re.compile(r"^[a-zA-Z0-9_ ()\[\]@,.;#-]+$")
    max_length: PositiveInt = 255


class RedisNamesSettings(TopicSettings):
    section: ClassVar[str] = "redis_names"
    model_config = topic_config(section=section)

    database: DatabaseNameLimit = Field(default_factory=DatabaseNameLimit)
    user: UserNameLimit = Field(default_factory=UserNameLimit)
    acl_and_role: AclAndRoleNameLimit = Field(default_factory=AclAndRoleNameLimit)
