import logging.config

from redis_enterprise_services.config.service.log_settings import LogFileSettings, LogSettings
from redis_enterprise_services.consts.log_formats import (
    DATE_FORMAT,
    JSON_DROPPED_FIELDS,
    LINE_FORMAT,
    LINE_FORMAT_DEFAULTS,
    ROOT_PROPAGATING_LOGGERS,
)
from redis_enterprise_services.logger.json_formatter import JsonFormatter
from redis_enterprise_services.logger.quiet import QuietRequestFilter

STREAM_HANDLER_CLASS: str = "logging.StreamHandler"
FILE_HANDLER_CLASS: str = "logging.handlers.RotatingFileHandler"


def configure_logging(*, settings: LogSettings) -> None:
    if settings.file.enabled:
        create_log_folder(settings=settings.file)
    logging.config.dictConfig(config=build_logging_dict_config(settings=settings))


def create_log_folder(*, settings: LogFileSettings) -> None:
    settings.path.parent.mkdir(parents=True, exist_ok=True)


def build_logging_dict_config(*, settings: LogSettings) -> dict[str, object]:
    handlers: dict[str, object] = {"console": console_handler(settings=settings)}
    if settings.file.enabled:
        handlers["file"] = file_handler(settings=settings.file)
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "line": {
                "format": LINE_FORMAT,
                "datefmt": DATE_FORMAT,
                "defaults": dict(LINE_FORMAT_DEFAULTS),
            },
            "json": {
                "()": JsonFormatter,
                "dropped_fields": list(JSON_DROPPED_FIELDS),
            },
        },
        "filters": {
            "quiet": {
                "()": QuietRequestFilter,
                "kept_level": settings.quiet_kept_level,
            }
        },
        "handlers": handlers,
        "root": {"level": settings.level, "handlers": list(handlers)},
        "loggers": {
            name: {"level": settings.level, "handlers": [], "propagate": True}
            for name in ROOT_PROPAGATING_LOGGERS
        },
    }


def console_handler(*, settings: LogSettings) -> dict[str, object]:
    return {
        "class": STREAM_HANDLER_CLASS,
        "formatter": settings.console_format.value,
        "stream": settings.stream,
        "filters": ["quiet"],
    }


def file_handler(*, settings: LogFileSettings) -> dict[str, object]:
    return {
        "class": FILE_HANDLER_CLASS,
        "formatter": settings.format.value,
        "filename": str(settings.path),
        "maxBytes": settings.max_bytes,
        "backupCount": settings.backup_count,
        "encoding": settings.encoding,
        "filters": ["quiet"],
    }
