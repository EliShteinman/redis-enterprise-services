import logging
from collections.abc import Awaitable, Callable, Sequence
from http import HTTPStatus

from fastapi import Request, Response
from fastapi.exceptions import RequestValidationError
from pydantic_core import ErrorDetails
from starlette.exceptions import HTTPException

from redis_enterprise_services.api.rejections.internal_error_report import report_internal_error
from redis_enterprise_services.api.rejections.rejection_error import FieldError, RejectionError
from redis_enterprise_services.api.rejections.rejection_response import rejection_response
from redis_enterprise_services.config.service.error_settings import ErrorCodeRule, ErrorSettings
from redis_enterprise_services.enums.errors import ApiErrorCode, ErrorCode, PublicErrorCode
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError

LOCATION_SEPARATOR: str = "."
API_ERROR_CODE_BY_HTTP_STATUS: dict[int, ApiErrorCode] = {
    HTTPStatus.BAD_REQUEST: ApiErrorCode.VALIDATION_ERROR,
    HTTPStatus.NOT_FOUND: ApiErrorCode.NOT_FOUND,
    HTTPStatus.METHOD_NOT_ALLOWED: ApiErrorCode.METHOD_NOT_ALLOWED,
}

logger: logging.Logger = logging.getLogger(name=__name__)


def service_error_handler(
    *, errors: ErrorSettings
) -> Callable[[Request, RedisEnterpriseServicesError], Awaitable[Response]]:
    async def handle(request: Request, error: RedisEnterpriseServicesError) -> Response:
        code: ErrorCode = errors.public_code_of(internal_code=error.code)
        rule: ErrorCodeRule = errors.rule_of(code=code)
        message: str = errors.messages.internal if code is PublicErrorCode.INTERNAL_ERROR else error.message
        log_service_error(error=error, status_code=rule.http_status)
        return rejection_response(
            request=request,
            status_code=rule.http_status,
            error=RejectionError(code=code, kind=rule.kind, message=message),
        )

    return handle


def validation_error_handler(
    *, errors: ErrorSettings
) -> Callable[[Request, RequestValidationError], Awaitable[Response]]:
    async def handle(request: Request, error: RequestValidationError) -> Response:
        field_errors: list[FieldError] = field_errors_from(error_details=error.errors())
        logger.info(msg=f"{ApiErrorCode.VALIDATION_ERROR}: {[detail.location for detail in field_errors]}")
        return rejection_response(
            request=request,
            status_code=errors.rule_of(code=ApiErrorCode.VALIDATION_ERROR).http_status,
            error=RejectionError(
                code=ApiErrorCode.VALIDATION_ERROR,
                kind=errors.rule_of(code=ApiErrorCode.VALIDATION_ERROR).kind,
                message=errors.messages.validation,
                details=field_errors,
            ),
        )

    return handle


def http_error_handler(*, errors: ErrorSettings) -> Callable[[Request, HTTPException], Awaitable[Response]]:
    async def handle(request: Request, error: HTTPException) -> Response:
        code: ApiErrorCode = API_ERROR_CODE_BY_HTTP_STATUS.get(error.status_code, ApiErrorCode.HTTP_ERROR)
        logger.info(msg=f"{code}: {request.method} {request.url.path}")
        return rejection_response(
            request=request,
            status_code=error.status_code
            if code is ApiErrorCode.HTTP_ERROR
            else errors.rule_of(code=code).http_status,
            error=RejectionError(code=code, kind=errors.rule_of(code=code).kind, message=str(error.detail)),
            headers=error.headers,
        )

    return handle


def log_service_error(*, error: RedisEnterpriseServicesError, status_code: int) -> None:
    if status_code < HTTPStatus.INTERNAL_SERVER_ERROR:
        logger.info(msg=error.coded_message())
        return
    report_internal_error(error=error, message=error.coded_message())


def field_errors_from(*, error_details: Sequence[ErrorDetails]) -> list[FieldError]:
    return [
        FieldError(
            location=LOCATION_SEPARATOR.join(str(part) for part in detail["loc"]), message=detail["msg"]
        )
        for detail in error_details
    ]
