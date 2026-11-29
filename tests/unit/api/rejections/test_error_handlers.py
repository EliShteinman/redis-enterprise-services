import asyncio
import json
from http import HTTPStatus

from fastapi import Request, Response

from redis_enterprise_services.api.rejections.error_handlers import service_error_handler
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.planning import InvalidNameError
from redis_enterprise_services.exceptions.saga import InvalidPlanError


def answer_to(*, error: RedisEnterpriseServicesError, errors: ErrorSettings) -> tuple[int, object]:
    request: Request = Request(scope={"type": "http", "method": "GET", "headers": [], "route": None})
    response: Response = asyncio.run(service_error_handler(errors=errors)(request, error))
    return response.status_code, json.loads(bytes(response.body))["error"]["message"]


def test_an_internal_error_is_answered_with_500_and_the_generic_message(
    error_settings: ErrorSettings,
) -> None:
    assert answer_to(error=InvalidPlanError(message="details of the plan"), errors=error_settings) == (
        HTTPStatus.INTERNAL_SERVER_ERROR,
        "internal error",
    )


def test_a_public_error_keeps_the_status_of_its_code_and_its_own_message(
    error_settings: ErrorSettings,
) -> None:
    assert answer_to(error=InvalidNameError(message="the name is invalid"), errors=error_settings) == (
        HTTPStatus.UNPROCESSABLE_CONTENT,
        "the name is invalid",
    )
