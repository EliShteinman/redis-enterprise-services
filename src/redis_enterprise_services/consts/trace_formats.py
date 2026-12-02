import re

TRACEPARENT_PATTERN: re.Pattern[str] = re.compile(
    r"^(?!ff)[0-9a-f]{2}-(?!0{32})[0-9a-f]{32}-(?!0{16})[0-9a-f]{16}-[0-9a-f]{2}$"
)
TRACE_ID_PATTERN: re.Pattern[str] = re.compile(r"^(?!0{32})[0-9a-f]{32}$")
