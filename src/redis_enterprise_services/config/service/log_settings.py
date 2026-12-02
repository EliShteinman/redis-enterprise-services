from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, NonNegativeInt, PositiveInt

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.enums.log import LogFormat, LogLevel, LogStream


class LogFileSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    format: LogFormat = LogFormat.JSON
    path: Path = Path("logs/app.log")
    max_bytes: PositiveInt = 10485760
    backup_count: NonNegativeInt = 5
    encoding: str = "utf-8"


class LogSettings(TopicSettings):
    section: ClassVar[str] = "log"
    model_config = topic_config(section=section)

    level: LogLevel = LogLevel.INFO
    stream: LogStream = LogStream.STDOUT
    console_format: LogFormat = LogFormat.LINE
    file: LogFileSettings = Field(default_factory=LogFileSettings)
    quiet_kept_level: LogLevel = LogLevel.WARNING
