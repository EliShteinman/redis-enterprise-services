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
    line_format: str = "%(asctime)s | %(levelname)-8s | %(name)s | trace_id=%(otelTraceID)s | %(message)s"
    line_format_defaults: dict[str, str] = Field(default_factory=lambda: {"otelTraceID": "0"})
    date_format: str = "%Y-%m-%dT%H:%M:%S%z"
    stream: LogStream = LogStream.STDOUT
    console_format: LogFormat = LogFormat.LINE
    json_dropped_fields: frozenset[str] = frozenset({"color_message"})
    file: LogFileSettings = Field(default_factory=LogFileSettings)
    root_propagating_loggers: list[str] = Field(
        default_factory=lambda: ["uvicorn", "uvicorn.error", "uvicorn.access"]
    )
    quiet_kept_level: LogLevel = LogLevel.WARNING
