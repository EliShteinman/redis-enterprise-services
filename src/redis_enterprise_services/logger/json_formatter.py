import json
import logging
from collections.abc import Collection
from operator import is_not_none

from redis_enterprise_services.consts.log_formats import OTEL_RECORD_FIELDS
from redis_enterprise_services.logger.log_line import LogLine, log_line_of

STANDARD_RECORD_FIELDS: frozenset[str] = (
    frozenset(vars(logging.makeLogRecord(dict={}))) | {"message", "asctime"} | OTEL_RECORD_FIELDS
)


class JsonFormatter(logging.Formatter):
    def __init__(self, *, dropped_fields: Collection[str]) -> None:
        super().__init__()
        self._excluded_from_extra: frozenset[str] = STANDARD_RECORD_FIELDS | frozenset(dropped_fields)

    def format(self, record: logging.LogRecord) -> str:
        line: LogLine = log_line_of(record=record, excluded_from_extra=self._excluded_from_extra)
        filled: dict[str, object] = {name: value for name, value in line if is_not_none(value)}
        return json.dumps(obj=filled, ensure_ascii=False, default=str)
