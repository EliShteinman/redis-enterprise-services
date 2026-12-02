from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from redis_enterprise_services.api.rejections.internal_error_report import report_internal_error
from redis_enterprise_services.api.rejections.rejection_error import RejectionError
from redis_enterprise_services.api.rejections.rejection_response import rejection_response
from redis_enterprise_services.consts.errors import ERROR_CODE_RULES
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.operations.errors.public_errors import unexpected_error


class UnexpectedErrorMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        try:
            return await call_next(request)
        except Exception as error:
            report_internal_error(error=error, message="unexpected error")
            published: PublicError = unexpected_error(error=error)
            return rejection_response(
                request=request,
                status_code=ERROR_CODE_RULES[published.code].http_status,
                error=RejectionError(code=published.code, kind=published.kind, message=published.message),
            )
