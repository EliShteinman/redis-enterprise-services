import re
from typing import Annotated

from fastapi import Depends, Header, Path
from fastapi.exceptions import RequestValidationError

from redis_enterprise_services.api.app_state_dependencies import config_from_app_state
from redis_enterprise_services.config.service_config import ServiceConfig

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
    config: Annotated[ServiceConfig, Depends(dependency=config_from_app_state)],
) -> None:
    ensure_matches(
        value=traceparent,
        pattern=config.api.traceparent_pattern,
        location=TRACEPARENT_LOCATION,
        message=config.errors.messages.traceparent,
    )


def checked_trace_id(
    trace_id: Annotated[
        str,
        Path(
            description="The trace_id the command returned: 32 lowercase hex characters, not all zeros.",
            examples=["4bf92f3577b34da6a3ce929d0e0e4736"],
        ),
    ],
    config: Annotated[ServiceConfig, Depends(dependency=config_from_app_state)],
) -> str:
    ensure_matches(
        value=trace_id,
        pattern=config.api.trace_id_pattern,
        location=TRACE_ID_LOCATION,
        message=config.errors.messages.trace_id,
    )
    return trace_id


def ensure_matches(*, value: str, pattern: re.Pattern[str], location: tuple[str, str], message: str) -> None:
    if pattern.fullmatch(value) is None:
        raise RequestValidationError(errors=[{"loc": location, "msg": message, "type": VALUE_ERROR_TYPE}])
