from collections.abc import Callable, Coroutine
from typing import Any, override

from fastapi import Request, Response
from fastapi.routing import APIRoute

from redis_enterprise_services.consts.api_paths import OPERATION_PATH
from redis_enterprise_services.consts.http_headers import LOCATION_HEADER
from redis_enterprise_services.telemetry.trace_id import current_trace_id


class CommandRoute(APIRoute):
    @override
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        accept_command: Callable[[Request], Coroutine[Any, Any, Response]] = super().get_route_handler()

        async def accept_and_point_to_operation(request: Request) -> Response:
            response: Response = await accept_command(request)
            response.headers[LOCATION_HEADER] = operation_location(
                public_url=request.app.state.public_url, trace_id=current_trace_id()
            )
            return response

        return accept_and_point_to_operation


def operation_location(*, public_url: str | None, trace_id: str) -> str:
    return f"{public_url or ''}{OPERATION_PATH.format(trace_id=trace_id)}"


def is_command_request(*, request: Request) -> bool:
    route: object = request.scope.get("route")
    return isinstance(route, CommandRoute) and request.method in (route.methods or set())
