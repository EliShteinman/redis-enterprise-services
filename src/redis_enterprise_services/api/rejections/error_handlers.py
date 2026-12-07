import logging
from collections.abc import Sequence
from http import HTTPStatus

from fastapi import Request, Response
from fastapi.exceptions import RequestValidationError
from pydantic_core import ErrorDetails
from starlette.exceptions import HTTPException

from redis_enterprise_services.api.rejections.internal_error_report import report_internal_error
from redis_enterprise_services.api.rejections.rejection_error import FieldError
from redis_enterprise_services.api.rejections.rejection_response import (
    rejection_error,
    rejection_for,
    rejection_response,
)
from redis_enterprise_services.consts.authentication import WWW_AUTHENTICATE_HEADER
from redis_enterprise_services.consts.errors import (
    API_ERROR_CODE_BY_HTTP_STATUS,
    ERROR_CODE_RULES,
    INTERNAL_ERROR_MESSAGE,
    LOCATION_SEPARATOR,
    UNAUTHENTICATED_MESSAGE,
    VALIDATION_ERROR_MESSAGE,
)
from redis_enterprise_services.enums.errors import ApiErrorCode, ErrorCode, PublicErrorCode
from redis_enterprise_services.exceptions.authentication import UnauthenticatedError
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.operations.errors.public_errors import public_code_of

logger: logging.Logger = logging.getLogger(name=__name__)


async def handle_service_error(request: Request, error: RedisEnterpriseServicesError) -> Response:
    code: ErrorCode = public_code_of(internal_code=error.code)
    message: str = INTERNAL_ERROR_MESSAGE if code is PublicErrorCode.INTERNAL_ERROR else error.message
    log_service_error(error=error, status_code=ERROR_CODE_RULES[code].http_status)
    return rejection_for(request=request, code=code, message=message)


async def handle_unauthenticated(request: Request, error: UnauthenticatedError) -> Response:
    logger.warning(msg=f"{error.coded_message()}: {request.method} {request.url.path}")
    return rejection_response(
        request=request,
        status_code=ERROR_CODE_RULES[ApiErrorCode.UNAUTHENTICATED].http_status,
        error=rejection_error(code=ApiErrorCode.UNAUTHENTICATED, message=UNAUTHENTICATED_MESSAGE),
        headers={WWW_AUTHENTICATE_HEADER: error.challenge},
    )


async def handle_validation_error(request: Request, error: RequestValidationError) -> Response:
    field_errors: list[FieldError] = field_errors_from(error_details=error.errors())
    logger.info(msg=f"{ApiErrorCode.VALIDATION_ERROR}: {[detail.location for detail in field_errors]}")
    return rejection_for(
        request=request,
        code=ApiErrorCode.VALIDATION_ERROR,
        message=VALIDATION_ERROR_MESSAGE,
        details=field_errors,
    )


async def handle_http_error(request: Request, error: HTTPException) -> Response:
    code: ApiErrorCode = API_ERROR_CODE_BY_HTTP_STATUS.get(error.status_code, ApiErrorCode.HTTP_ERROR)
    logger.info(msg=f"{code}: {request.method} {request.url.path}")
    return rejection_response(
        request=request,
        status_code=http_rejection_status(code=code, received_status=error.status_code),
        error=rejection_error(code=code, message=str(error.detail)),
        headers=error.headers,
    )


def http_rejection_status(*, code: ApiErrorCode, received_status: int) -> int:
    if code is ApiErrorCode.HTTP_ERROR:
        return received_status
    return ERROR_CODE_RULES[code].http_status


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
