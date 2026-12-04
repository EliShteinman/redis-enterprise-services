from collections.abc import Mapping

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from redis_enterprise_services.api.rejections.rejected_operation import RejectedOperation
from redis_enterprise_services.api.rejections.rejected_request import RejectedRequest
from redis_enterprise_services.api.rejections.rejection_error import FieldError, RejectionError
from redis_enterprise_services.api.routes.command_route_tag import is_command_request
from redis_enterprise_services.consts.errors import ERROR_CODE_RULES
from redis_enterprise_services.enums.errors import ErrorCode
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.models.error_code_rule import ErrorCodeRule
from redis_enterprise_services.telemetry.trace_id import current_trace_id_or_zeros


def rejection_for(
    *,
    request: Request,
    code: ErrorCode,
    message: str,
    details: list[FieldError] | None = None,
    status_code: int | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    rule: ErrorCodeRule = ERROR_CODE_RULES[code]
    return rejection_response(
        request=request,
        status_code=status_code or rule.http_status,
        error=RejectionError(code=code, kind=rule.kind, message=message, details=details),
        headers=headers,
    )


def rejection_response(
    *, request: Request, status_code: int, error: RejectionError, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=rejection_body(request=request, error=error).model_dump(mode="json"),
        headers=headers,
    )


def rejection_body(*, request: Request, error: RejectionError) -> BaseModel:
    trace_id: str = current_trace_id_or_zeros()
    if is_command_request(request=request):
        return RejectedOperation(trace_id=trace_id, status=OperationStatus.REJECTED, error=error)
    return RejectedRequest(trace_id=trace_id, error=error)
