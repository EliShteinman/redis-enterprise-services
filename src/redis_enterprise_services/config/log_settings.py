from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, NonNegativeInt, PositiveInt

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.enums.log import LogFormat, LogLevel, LogStream


class LogFileSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool
    format: LogFormat
    path: Path
    max_bytes: PositiveInt
    backup_count: NonNegativeInt
    encoding: str


class LogSettings(TopicSettings):
    section: ClassVar[str] = "log"
    model_config = topic_config(section=section)

    level: LogLevel
    line_format: str
    line_format_defaults: dict[str, str]
    date_format: str
    stream: LogStream
    console_format: LogFormat
    json_dropped_fields: frozenset[str]
    file: LogFileSettings
    root_propagating_loggers: list[str]
    quiet_kept_level: LogLevel
