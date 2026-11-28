from collections.abc import Callable
from typing import Any

from fastapi import FastAPI

from redis_enterprise_services.config.error_settings import ErrorSettings
from redis_enterprise_services.enums.errors import ApiErrorCode, PublicErrorCode

type OpenApiSchema = dict[str, Any]


def openapi_with_error_descriptions(*, app: FastAPI, errors: ErrorSettings) -> Callable[[], OpenApiSchema]:
    def openapi() -> OpenApiSchema:
        if app.openapi_schema is None:
            described_errors(schema=FastAPI.openapi(app), errors=errors)
        return app.openapi_schema or {}

    return openapi


def described_errors(*, schema: OpenApiSchema, errors: ErrorSettings) -> None:
    models: OpenApiSchema = schema.get("components", {}).get("schemas", {})
    kinds: str = errors.kinds_description()
    descriptions: dict[str, tuple[str, str]] = {
        "PublicError": (
            errors.descriptions.public_code.format(
                meanings=errors.meanings_description(codes=PublicErrorCode)
            ),
            errors.descriptions.public_kind.format(kinds=kinds),
        ),
        "RejectionError": (
            errors.descriptions.rejection_code.format(
                meanings=errors.meanings_description(codes=[*ApiErrorCode, *PublicErrorCode])
            ),
            errors.descriptions.rejection_kind.format(kinds=kinds),
        ),
    }
    for model_name, (code_description, kind_description) in descriptions.items():
        properties: OpenApiSchema | None = models.get(model_name, {}).get("properties")
        if properties is not None:
            properties["code"]["description"] = code_description
            properties["kind"]["description"] = kind_description
