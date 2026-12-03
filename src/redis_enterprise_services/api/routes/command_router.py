from collections.abc import Callable
from http import HTTPMethod, HTTPStatus
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Request
from fastapi.openapi.models import Example
from pydantic import BaseModel

from redis_enterprise_services.api.routes.accepted_operation import (
    ACCEPTED_OPERATION_OPENAPI_RESPONSE,
    AcceptedOperation,
)
from redis_enterprise_services.api.routes.command_route import COMMAND_ROUTE_TAG
from redis_enterprise_services.api.tracing import require_traceparent
from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.telemetry.trace_id import current_trace_id


def command_router[TRequest: BaseModel](
    *,
    path: str,
    endpoint_name: str,
    request_type: type[TRequest],
    request_examples: dict[str, Example],
    rejection_responses: dict[int | str, dict[str, Any]],
    starter_from_app_state: Callable[[Request], CommandStarter[TRequest, Any]],
) -> APIRouter:
    def start_once(
        command_request: TRequest,
        starter: Annotated[CommandStarter[TRequest, Any], Depends(dependency=starter_from_app_state)],
    ) -> AcceptedOperation:
        trace_id: str = current_trace_id()
        starter.start_once(trace_id=trace_id, request=command_request)
        return AcceptedOperation(trace_id=trace_id)

    start_once.__annotations__["command_request"] = Annotated[
        request_type, Body(openapi_examples=request_examples)
    ]
    router: APIRouter = APIRouter(
        tags=[COMMAND_ROUTE_TAG],
        dependencies=[Depends(dependency=require_traceparent)],
        responses=rejection_responses,
    )
    router.add_api_route(
        path=path,
        endpoint=start_once,
        methods=[HTTPMethod.POST],
        name=endpoint_name,
        status_code=HTTPStatus.ACCEPTED,
        response_model=AcceptedOperation,
        responses=ACCEPTED_OPERATION_OPENAPI_RESPONSE,
    )
    return router
