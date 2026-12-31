from collections.abc import Callable
from http import HTTPMethod, HTTPStatus
from typing import Any

from fastapi import APIRouter, Depends

from redis_enterprise_services.api.rejections.rejection_openapi_responses import COMMAND_REJECTION_RESPONSES
from redis_enterprise_services.api.routes.accepted_operation import (
    ACCEPTED_OPERATION_OPENAPI_RESPONSE,
    AcceptedOperation,
)
from redis_enterprise_services.api.routes.command_route import CommandRoute
from redis_enterprise_services.api.tracing import require_traceparent
from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.enums.route_group import RouteGroup
from redis_enterprise_services.telemetry.trace_id import current_trace_id


def start_once[TRequest](*, starter: CommandStarter[TRequest, Any], request: TRequest) -> AcceptedOperation:
    trace_id: str = current_trace_id()
    starter.start_once(trace_id=trace_id, request=request)
    return AcceptedOperation(trace_id=trace_id)


def command_router(*, group: RouteGroup, path: str, endpoint: Callable[..., AcceptedOperation]) -> APIRouter:
    router: APIRouter = APIRouter(
        route_class=CommandRoute,
        tags=[group],
        dependencies=[Depends(dependency=require_traceparent)],
        responses=COMMAND_REJECTION_RESPONSES,
    )
    router.add_api_route(
        path=path,
        endpoint=endpoint,
        methods=[HTTPMethod.POST],
        status_code=HTTPStatus.ACCEPTED,
        response_model=AcceptedOperation,
        responses=ACCEPTED_OPERATION_OPENAPI_RESPONSE,
    )
    return router
