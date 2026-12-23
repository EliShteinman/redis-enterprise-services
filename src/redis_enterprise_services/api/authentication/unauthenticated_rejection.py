import logging
from collections.abc import Iterator

from fastapi import FastAPI, Request, Response
from fastapi.requests import HTTPConnection
from fastapi.routing import iter_route_contexts
from starlette.authentication import AuthenticationError
from starlette.routing import BaseRoute, Match

from redis_enterprise_services.api.rejections.rejection_response import rejection_error, rejection_response
from redis_enterprise_services.consts.authentication import BASIC_CHALLENGE, WWW_AUTHENTICATE_HEADER
from redis_enterprise_services.consts.errors import ERROR_CODE_RULES, UNAUTHENTICATED_MESSAGE
from redis_enterprise_services.enums.errors import ApiErrorCode

logger: logging.Logger = logging.getLogger(name=__name__)


def reject_unauthenticated(connection: HTTPConnection, error: AuthenticationError) -> Response:
    request: Request = request_with_its_route(connection=connection)
    logger.warning(msg=f"{ApiErrorCode.UNAUTHENTICATED}: {error}: {request.method} {request.url.path!r}")
    return rejection_response(
        request=request,
        status_code=ERROR_CODE_RULES[ApiErrorCode.UNAUTHENTICATED].http_status,
        error=rejection_error(code=ApiErrorCode.UNAUTHENTICATED, message=UNAUTHENTICATED_MESSAGE),
        headers={WWW_AUTHENTICATE_HEADER: BASIC_CHALLENGE},
    )


def request_with_its_route(*, connection: HTTPConnection) -> Request:
    app: FastAPI = connection.scope["app"]
    routes: Iterator[BaseRoute] = (context.original_route for context in iter_route_contexts(app.routes))
    route: BaseRoute | None = next(
        (route for route in routes if route.matches(connection.scope)[0] is Match.FULL), None
    )
    return Request(scope={**connection.scope, "route": route})
