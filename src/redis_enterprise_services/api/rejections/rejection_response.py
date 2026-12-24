from collections.abc import Mapping

from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from redis_enterprise_services.api.rejections.rejected_operation import RejectedOperation
from redis_enterprise_services.api.rejections.rejected_request import RejectedRequest
from redis_enterprise_services.api.rejections.rejection_error import FieldError, RejectionError
from redis_enterprise_services.api.routes.command_route import is_command_request
from redis_enterprise_services.consts.errors import ERROR_CODE_RULES
from redis_enterprise_services.consts.metrics import UNKNOWN_ROUTE
from redis_enterprise_services.enums.errors import ErrorCode
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.telemetry.service_metrics import count_refused_request
from redis_enterprise_services.telemetry.trace_id import current_trace_id_or_zeros


def rejection_for(
    *, request: Request, code: ErrorCode, message: str, details: list[FieldError] | None = None
) -> JSONResponse:
    return rejection_response(
        request=request,
        status_code=ERROR_CODE_RULES[code].http_status,
        error=rejection_error(code=code, message=message, details=details),
    )


def rejection_error(
    *, code: ErrorCode, message: str, details: list[FieldError] | None = None
) -> RejectionError:
    return RejectionError(code=code, kind=ERROR_CODE_RULES[code].kind, message=message, details=details)


def rejection_response(
    *, request: Request, status_code: int, error: RejectionError, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    count_refused_request(route=route_path(request=request), error_code=error.code)
    return JSONResponse(
        status_code=status_code,
        content=rejection_body(request=request, error=error).model_dump(mode="json"),
        headers=headers,
    )


def route_path(*, request: Request) -> str:
    route: object = request.scope.get("route")
    return route.path if isinstance(route, APIRoute) else UNKNOWN_ROUTE


def rejection_body(*, request: Request, error: RejectionError) -> RejectedOperation | RejectedRequest:
    trace_id: str = current_trace_id_or_zeros()
    if is_command_request(request=request):
        return RejectedOperation(trace_id=trace_id, status=OperationStatus.REJECTED, error=error)
    return RejectedRequest(trace_id=trace_id, error=error)
