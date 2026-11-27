from http import HTTPStatus
from typing import Any

from pydantic import BaseModel, Field

ACCEPTED_OPERATION_OPENAPI_RESPONSE: dict[int | str, dict[str, Any]] = {
    int(HTTPStatus.ACCEPTED): {
        "description": "The command is accepted and runs in the background. Its state and result "
        "are read only from GET /v1/operations/{trace_id}. One trace id means one operation: a repeat "
        "with the same trace id (the parent id and the body are not compared) starts nothing and gets "
        "the same answer."
    }
}


class AcceptedOperation(BaseModel):
    trace_id: str = Field(
        description="The trace ID from the traceparent header. Read the operation's state and result with it "
        "from GET /v1/operations/{trace_id}. One trace ID is one operation, so start a new trace for each "
        "command.",
        examples=["4bf92f3577b34da6a3ce929d0e0e4736"],
    )
