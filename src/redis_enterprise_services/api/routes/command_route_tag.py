from fastapi import Request
from fastapi.routing import APIRoute

COMMAND_ROUTE_TAG: str = "commands"


def is_command_request(*, request: Request) -> bool:
    route: object = request.scope.get("route")
    return (
        isinstance(route, APIRoute)
        and COMMAND_ROUTE_TAG in route.tags
        and request.method in (route.methods or set())
    )
