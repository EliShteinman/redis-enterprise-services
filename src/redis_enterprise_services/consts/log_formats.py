NO_TRACE: str = "0"
TRACE_ID_ATTRIBUTE: str = "otelTraceID"
SPAN_ID_ATTRIBUTE: str = "otelSpanID"
TRACE_FIELDS: dict[str, str] = {"trace_id": TRACE_ID_ATTRIBUTE, "span_id": SPAN_ID_ATTRIBUTE}
OTEL_RECORD_FIELDS: frozenset[str] = frozenset(
    {TRACE_ID_ATTRIBUTE, SPAN_ID_ATTRIBUTE, "otelTraceSampled", "otelServiceName"}
)

LINE_FORMAT: str = (
    f"%(asctime)s | %(levelname)-8s | %(name)s | trace_id=%({TRACE_ID_ATTRIBUTE})s | %(message)s"
)
LINE_FORMAT_DEFAULTS: dict[str, str] = {TRACE_ID_ATTRIBUTE: NO_TRACE}
DATE_FORMAT: str = "%Y-%m-%dT%H:%M:%S%z"
JSON_DROPPED_FIELDS: frozenset[str] = frozenset({"color_message"})
ROOT_PROPAGATING_LOGGERS: tuple[str, ...] = ("uvicorn", "uvicorn.error", "uvicorn.access")
