from http import HTTPStatus
from typing import Any

from pydantic import BaseModel

from redis_enterprise_services.api.rejections.rejected_operation import RejectedOperation
from redis_enterprise_services.api.rejections.rejected_request import RejectedRequest


def rejection_openapi_responses(
    *, model: type[BaseModel], statuses: tuple[HTTPStatus, ...]
) -> dict[int | str, dict[str, Any]]:
    return {int(status): {"model": model} for status in statuses}


CREATION_ROUTE_REJECTION_RESPONSES: dict[int | str, dict[str, Any]] = rejection_openapi_responses(
    model=RejectedOperation,
    statuses=(HTTPStatus.UNPROCESSABLE_CONTENT, HTTPStatus.INTERNAL_SERVER_ERROR),
)
CRDB_CREATION_ROUTE_REJECTION_RESPONSES: dict[int | str, dict[str, Any]] = rejection_openapi_responses(
    model=RejectedOperation,
    statuses=(HTTPStatus.UNPROCESSABLE_CONTENT, HTTPStatus.INTERNAL_SERVER_ERROR),
)
DELETION_ROUTE_REJECTION_RESPONSES: dict[int | str, dict[str, Any]] = rejection_openapi_responses(
    model=RejectedOperation,
    statuses=(HTTPStatus.UNPROCESSABLE_CONTENT, HTTPStatus.INTERNAL_SERVER_ERROR),
)
CRDB_DELETION_ROUTE_REJECTION_RESPONSES: dict[int | str, dict[str, Any]] = rejection_openapi_responses(
    model=RejectedOperation,
    statuses=(HTTPStatus.UNPROCESSABLE_CONTENT, HTTPStatus.INTERNAL_SERVER_ERROR),
)
PERMISSIONS_UPDATE_ROUTE_REJECTION_RESPONSES: dict[int | str, dict[str, Any]] = rejection_openapi_responses(
    model=RejectedOperation,
    statuses=(HTTPStatus.UNPROCESSABLE_CONTENT, HTTPStatus.INTERNAL_SERVER_ERROR),
)
CRDB_PERMISSIONS_UPDATE_ROUTE_REJECTION_RESPONSES: dict[int | str, dict[str, Any]] = (
    rejection_openapi_responses(
        model=RejectedOperation,
        statuses=(HTTPStatus.UNPROCESSABLE_CONTENT, HTTPStatus.INTERNAL_SERVER_ERROR),
    )
)
CRDB_SITE_ADDITION_ROUTE_REJECTION_RESPONSES: dict[int | str, dict[str, Any]] = rejection_openapi_responses(
    model=RejectedOperation,
    statuses=(HTTPStatus.UNPROCESSABLE_CONTENT, HTTPStatus.INTERNAL_SERVER_ERROR),
)
CRDB_SITE_REMOVAL_ROUTE_REJECTION_RESPONSES: dict[int | str, dict[str, Any]] = rejection_openapi_responses(
    model=RejectedOperation,
    statuses=(HTTPStatus.UNPROCESSABLE_CONTENT, HTTPStatus.INTERNAL_SERVER_ERROR),
)
OPERATION_ROUTE_REJECTION_RESPONSES: dict[int | str, dict[str, Any]] = rejection_openapi_responses(
    model=RejectedRequest,
    statuses=(HTTPStatus.NOT_FOUND, HTTPStatus.UNPROCESSABLE_CONTENT, HTTPStatus.INTERNAL_SERVER_ERROR),
)
