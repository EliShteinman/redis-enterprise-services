# The field docstrings below are the field descriptions in the OpenAPI contract.
from http import HTTPStatus
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.consts.http_headers import LOCATION_HEADER

ACCEPTED_OPERATION_OPENAPI_RESPONSE: dict[int | str, dict[str, Any]] = {
    int(HTTPStatus.ACCEPTED): {
        "description": "The command is accepted and runs in the background. Its state and result "
        "are read only from GET /v1/operations/{trace_id}. One trace id means one operation: a repeat "
        "with the same trace id (the parent id and the body are not compared) starts nothing and gets "
        "the same answer.",
        "headers": {
            LOCATION_HEADER: {
                "description": "Where to read the operation: GET /v1/operations/{trace_id}, with the "
                "configured public URL of the service in front of it, or only the path when none is set.",
                "required": True,
                "schema": {"type": "string"},
                "example": "https://gateway.example/redis/v1/operations/4bf92f3577b34da6a3ce929d0e0e4736",
            }
        },
    }
}


class AcceptedOperation(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    trace_id: str = Field(examples=["4bf92f3577b34da6a3ce929d0e0e4736"])
    """The trace ID from the traceparent header. Read the operation's state and result with it from GET
    /v1/operations/{trace_id}. One trace ID is one operation, so start a new trace for each command."""
