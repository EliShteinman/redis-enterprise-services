from typing import ClassVar

from pydantic import JsonValue

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config


class DatabaseDefaultsSettings(TopicSettings):
    section: ClassVar[str] = "database_defaults"
    model_config = topic_config(section=section)

    database: dict[str, JsonValue]
    persistence_values: dict[str, dict[str, JsonValue]]
    sharding_values: dict[str, JsonValue]
