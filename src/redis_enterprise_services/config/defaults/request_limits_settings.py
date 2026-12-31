from typing import ClassVar

from pydantic import Field, PositiveInt

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.consts.redis_rules import PASSWORD_MIN_LENGTH, SHARDS_COUNT_MAX


class RequestLimitsSettings(TopicSettings):
    section: ClassVar[str] = "request_limits"
    model_config = topic_config(section=section)

    acl_rule_max_length: PositiveInt = 256
    acl_rule_symbols: str = "+-@~%&*.:_{}"
    shards_count_max: PositiveInt = Field(default=50, le=SHARDS_COUNT_MAX)
    memory_size_max: PositiveInt = 805306368000
    default_user_password_max_length: PositiveInt = Field(default=50, ge=PASSWORD_MIN_LENGTH)
