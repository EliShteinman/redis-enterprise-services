import logging
import traceback
from datetime import UTC, datetime

from pydantic import BaseModel

from redis_enterprise_services.consts.log_formats import NO_TRACE, SPAN_ID_ATTRIBUTE, TRACE_ID_ATTRIBUTE


class LogLine(BaseModel):
    timestamp: str
    level: str
    logger: str
    message: str
    trace_id: str | None = None
    span_id: str | None = None
    extra: dict[str, object] | None = None
    exception: str | None = None
    stack: str | None = None


def log_line_of(*, record: logging.LogRecord, excluded_from_extra: frozenset[str]) -> LogLine:
    return LogLine(
        timestamp=datetime.fromtimestamp(record.created, tz=UTC).isoformat(timespec="milliseconds"),
        level=record.levelname,
        logger=record.name,
        message=record.getMessage(),
        trace_id=trace_value_of(record=record, attribute=TRACE_ID_ATTRIBUTE),
        span_id=trace_value_of(record=record, attribute=SPAN_ID_ATTRIBUTE),
        extra=extra_fields_of(record=record, excluded_from_extra=excluded_from_extra) or None,
        exception="".join(traceback.format_exception(*record.exc_info)) if record.exc_info else None,
        stack=record.stack_info or None,
    )


def trace_value_of(*, record: logging.LogRecord, attribute: str) -> str | None:
    value: str = getattr(record, attribute, NO_TRACE)
    return None if value == NO_TRACE else value


def extra_fields_of(*, record: logging.LogRecord, excluded_from_extra: frozenset[str]) -> dict[str, object]:
    return {name: value for name, value in vars(record).items() if name not in excluded_from_extra}
