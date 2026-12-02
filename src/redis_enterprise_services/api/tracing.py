import re
from typing import Annotated

from fastapi import Header, Path
from fastapi.exceptions import RequestValidationError

from redis_enterprise_services.consts.errors import TRACE_ID_ERROR_MESSAGE, TRACEPARENT_ERROR_MESSAGE
from redis_enterprise_services.consts.trace_formats import TRACE_ID_PATTERN, TRACEPARENT_PATTERN

TRACEPARENT_LOCATION: tuple[str, str] = ("header", "traceparent")
TRACE_ID_LOCATION: tuple[str, str] = ("path", "trace_id")
VALUE_ERROR_TYPE: str = "value_error"


def require_traceparent(
    traceparent: Annotated[
        str,
        Header(
            description="The W3C traceparent of the call. Its trace id is the trace_id of the operation.",
            examples=["00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"],
        ),
    ],
) -> None:
    ensure_matches(
        value=traceparent,
        pattern=TRACEPARENT_PATTERN,
        location=TRACEPARENT_LOCATION,
        message=TRACEPARENT_ERROR_MESSAGE,
    )


def checked_trace_id(
    trace_id: Annotated[
        str,
        Path(
            description="The trace_id the command returned: 32 lowercase hex characters, not all zeros.",
            examples=["4bf92f3577b34da6a3ce929d0e0e4736"],
        ),
    ],
) -> str:
    ensure_matches(
        value=trace_id,
        pattern=TRACE_ID_PATTERN,
        location=TRACE_ID_LOCATION,
        message=TRACE_ID_ERROR_MESSAGE,
    )
    return trace_id


def ensure_matches(*, value: str, pattern: re.Pattern[str], location: tuple[str, str], message: str) -> None:
    if pattern.fullmatch(value) is None:
        raise RequestValidationError(errors=[{"loc": location, "msg": message, "type": VALUE_ERROR_TYPE}])
