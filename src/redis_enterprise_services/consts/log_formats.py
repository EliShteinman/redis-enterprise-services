LINE_FORMAT: str = "%(asctime)s | %(levelname)-8s | %(name)s | trace_id=%(otelTraceID)s | %(message)s"
LINE_FORMAT_DEFAULTS: dict[str, str] = {"otelTraceID": "0"}
DATE_FORMAT: str = "%Y-%m-%dT%H:%M:%S%z"
JSON_DROPPED_FIELDS: frozenset[str] = frozenset({"color_message"})
ROOT_PROPAGATING_LOGGERS: tuple[str, ...] = ("uvicorn", "uvicorn.error", "uvicorn.access")
