import re
from typing import ClassVar

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config


class ApiSettings(TopicSettings):
    section: ClassVar[str] = "api"
    model_config = topic_config(section=section)

    liveness_path: str = "/health"
    traceparent_pattern: re.Pattern[str] = re.compile(
        r"^(?!ff)[0-9a-f]{2}-(?!0{32})[0-9a-f]{32}-(?!0{16})[0-9a-f]{16}-[0-9a-f]{2}$"
    )
    trace_id_pattern: re.Pattern[str] = re.compile(r"^(?!0{32})[0-9a-f]{32}$")
