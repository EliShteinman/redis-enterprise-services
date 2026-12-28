from collections.abc import Iterable
from http import HTTPStatus

from pydantic import BaseModel

from redis_enterprise_services.api.openapi.schema_fields import OpenApiSchema, field_schema
from redis_enterprise_services.api.rejections.rejection_error import RejectionError
from redis_enterprise_services.consts.error_descriptions import (
    CODE_DESCRIPTION,
    PUBLIC_KIND_DESCRIPTION,
    REJECTION_KIND_DESCRIPTION,
    ROUTE_REJECTION_DESCRIPTIONS,
)
from redis_enterprise_services.consts.errors import ERROR_CODE_RULES, ERROR_KIND_MEANINGS
from redis_enterprise_services.enums.errors import ApiErrorCode, ErrorCode, PublicErrorCode
from redis_enterprise_services.exceptions.contract import OpenApiContractMismatchError
from redis_enterprise_services.operations.errors.public_error import PublicError


def describe_errors(*, schema: OpenApiSchema) -> None:
    kinds: str = kinds_description()
    describe_code_and_kind(
        schema=schema,
        model=PublicError,
        code=CODE_DESCRIPTION.format(meanings=meanings_description(codes=PublicErrorCode)),
        kind=PUBLIC_KIND_DESCRIPTION.format(kinds=kinds),
    )
    describe_code_and_kind(
        schema=schema,
        model=RejectionError,
        code=CODE_DESCRIPTION.format(meanings=meanings_description(codes=[*ApiErrorCode, *PublicErrorCode])),
        kind=REJECTION_KIND_DESCRIPTION.format(kinds=kinds),
    )


def describe_code_and_kind(*, schema: OpenApiSchema, model: type[BaseModel], code: str, kind: str) -> None:
    field_schema(schema=schema, model=model, field="code")["description"] = code
    field_schema(schema=schema, model=model, field="kind")["description"] = kind


def describe_route_rejections(*, schema: OpenApiSchema) -> None:
    for path, description_by_status in ROUTE_REJECTION_DESCRIPTIONS.items():
        for operation in route_operations(schema=schema, path=path):
            for status, description in description_by_status.items():
                declared_response(operation=operation, status=status, path=path)["description"] = description


def route_operations(*, schema: OpenApiSchema, path: str) -> Iterable[OpenApiSchema]:
    paths: OpenApiSchema = schema.get("paths", {})
    if path not in paths:
        raise OpenApiContractMismatchError(
            message=f"ROUTE_REJECTION_DESCRIPTIONS names {path}, which is not a route"
        )
    return paths[path].values()


def declared_response(*, operation: OpenApiSchema, status: HTTPStatus, path: str) -> OpenApiSchema:
    responses: OpenApiSchema = operation.get("responses", {})
    if str(status) not in responses:
        raise OpenApiContractMismatchError(
            message=f"ROUTE_REJECTION_DESCRIPTIONS names status {status} of {path}, "
            "which the route does not declare"
        )
    return responses[str(status)]


def meanings_description(*, codes: Iterable[ErrorCode]) -> str:
    return ", ".join(f"{code} ({ERROR_CODE_RULES[code].meaning})" for code in codes)


def kinds_description() -> str:
    return ", ".join(f"{kind} ({meaning})" for kind, meaning in ERROR_KIND_MEANINGS.items())
