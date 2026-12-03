from collections.abc import Callable, Iterable
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel

from redis_enterprise_services.api.rejections.rejection_error import RejectionError
from redis_enterprise_services.api.tracing import TRACE_ID_LOCATION, TRACEPARENT_LOCATION
from redis_enterprise_services.consts.error_descriptions import (
    PUBLIC_CODE_DESCRIPTION,
    PUBLIC_KIND_DESCRIPTION,
    REJECTION_CODE_DESCRIPTION,
    REJECTION_KIND_DESCRIPTION,
    ROUTE_REJECTION_DESCRIPTIONS,
)
from redis_enterprise_services.consts.errors import ERROR_CODE_RULES, ERROR_KIND_MEANINGS
from redis_enterprise_services.consts.redis_rules import (
    CRDB_COMPRESSION_MAX,
    CRDB_COMPRESSION_MIN,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    SHARDS_COUNT_MAX,
)
from redis_enterprise_services.consts.trace_formats import TRACE_ID_PATTERN, TRACEPARENT_PATTERN
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.enums.errors import ApiErrorCode, ErrorCode, PublicErrorCode
from redis_enterprise_services.exceptions.contract import OpenApiContractMismatchError
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.planning.creation.request_rules import ACL_RULE_REGEX
from redis_enterprise_services.planning.spec.database_spec import CrdbSpec, DatabaseUserSpec
from redis_enterprise_services.planning.spec.desired_user import DesiredUser

type OpenApiSchema = dict[str, Any]

INTEGER_TYPE: str = "integer"
STRING_TYPE: str = "string"


def openapi_with_contract_details(*, app: FastAPI) -> Callable[[], OpenApiSchema]:
    def openapi() -> OpenApiSchema:
        if app.openapi_schema is None:
            schema: OpenApiSchema = FastAPI.openapi(app)
            app.openapi_schema = None
            described_errors(schema=schema)
            described_route_rejections(schema=schema)
            with_redis_rules(schema=schema)
            with_parameter_patterns(schema=schema)
            app.openapi_schema = schema
        return app.openapi_schema or {}

    return openapi


def described_errors(*, schema: OpenApiSchema) -> None:
    kinds: str = kinds_description()
    descriptions: dict[type[BaseModel], tuple[str, str]] = {
        PublicError: (
            PUBLIC_CODE_DESCRIPTION.format(meanings=meanings_description(codes=PublicErrorCode)),
            PUBLIC_KIND_DESCRIPTION.format(kinds=kinds),
        ),
        RejectionError: (
            REJECTION_CODE_DESCRIPTION.format(
                meanings=meanings_description(codes=[*ApiErrorCode, *PublicErrorCode])
            ),
            REJECTION_KIND_DESCRIPTION.format(kinds=kinds),
        ),
    }
    for model, (code_description, kind_description) in descriptions.items():
        field_schema(schema=schema, model=model, field="code")["description"] = code_description
        field_schema(schema=schema, model=model, field="kind")["description"] = kind_description


def described_route_rejections(*, schema: OpenApiSchema) -> None:
    paths: OpenApiSchema = schema.get("paths", {})
    for path, description_by_status in ROUTE_REJECTION_DESCRIPTIONS.items():
        if path not in paths:
            raise OpenApiContractMismatchError(
                message=f"ROUTE_REJECTION_DESCRIPTIONS names {path}, which is not a route"
            )
        for operation in paths[path].values():
            responses: OpenApiSchema = operation.get("responses", {})
            for status, description in description_by_status.items():
                if str(status) not in responses:
                    raise OpenApiContractMismatchError(
                        message=f"ROUTE_REJECTION_DESCRIPTIONS names status {status} of {path}, "
                        "which the route does not declare"
                    )
                responses[str(status)]["description"] = description


def with_redis_rules(*, schema: OpenApiSchema) -> None:
    password: OpenApiSchema = field_schema(schema=schema, model=DatabaseUserSpec, field="password")
    password["minLength"] = PASSWORD_MIN_LENGTH
    password["maxLength"] = PASSWORD_MAX_LENGTH
    field_schema(schema=schema, model=DatabaseUserSpec, field="acl_rule")["pattern"] = ACL_RULE_REGEX.pattern
    desired_password: OpenApiSchema = typed_schema(
        schema=schema, model=DesiredUser, field="password", json_type=STRING_TYPE
    )
    desired_password["minLength"] = PASSWORD_MIN_LENGTH
    desired_password["maxLength"] = PASSWORD_MAX_LENGTH
    field_schema(schema=schema, model=DesiredUser, field="acl_rule")["pattern"] = ACL_RULE_REGEX.pattern
    compression: OpenApiSchema = integer_schema(schema=schema, model=CrdbSpec, field="compression")
    compression["minimum"] = CRDB_COMPRESSION_MIN
    compression["maximum"] = CRDB_COMPRESSION_MAX
    integer_schema(schema=schema, model=NewDatabase, field="shards_count")["maximum"] = SHARDS_COUNT_MAX


def with_parameter_patterns(*, schema: OpenApiSchema) -> None:
    pattern_by_location: dict[tuple[str, str], str] = {
        TRACEPARENT_LOCATION: TRACEPARENT_PATTERN.pattern,
        TRACE_ID_LOCATION: TRACE_ID_PATTERN.pattern,
    }
    patterned: set[tuple[str, str]] = set()
    for path_item in schema.get("paths", {}).values():
        for operation in path_item.values():
            for parameter in operation.get("parameters", []):
                location: tuple[str, str] = (parameter["in"], parameter["name"])
                if location in pattern_by_location:
                    parameter["schema"]["pattern"] = pattern_by_location[location]
                    patterned.add(location)
    unused: set[tuple[str, str]] = set(pattern_by_location) - patterned
    if unused:
        raise OpenApiContractMismatchError(message=f"no route takes the parameters {sorted(unused)}")


def field_schema(*, schema: OpenApiSchema, model: type[BaseModel], field: str) -> OpenApiSchema:
    models: OpenApiSchema = schema.get("components", {}).get("schemas", {})
    if model.__name__ not in models:
        raise OpenApiContractMismatchError(message=f"the OpenAPI schema has no model {model.__name__}")
    properties: OpenApiSchema = models[model.__name__].get("properties", {})
    if field not in properties:
        raise OpenApiContractMismatchError(
            message=f"the OpenAPI schema of {model.__name__} has no field {field}"
        )
    return properties[field]


def integer_schema(*, schema: OpenApiSchema, model: type[BaseModel], field: str) -> OpenApiSchema:
    return typed_schema(schema=schema, model=model, field=field, json_type=INTEGER_TYPE)


def typed_schema(
    *, schema: OpenApiSchema, model: type[BaseModel], field: str, json_type: str
) -> OpenApiSchema:
    found: OpenApiSchema = field_schema(schema=schema, model=model, field=field)
    for candidate in (found, *found.get("anyOf", [])):
        if candidate.get("type") == json_type:
            return candidate
    raise OpenApiContractMismatchError(
        message=f"the OpenAPI schema of {model.__name__}.{field} is not {json_type}"
    )


def meanings_description(*, codes: Iterable[ErrorCode]) -> str:
    return ", ".join(f"{code} ({ERROR_CODE_RULES[code].meaning})" for code in codes)


def kinds_description() -> str:
    return ", ".join(f"{kind} ({meaning})" for kind, meaning in ERROR_KIND_MEANINGS.items())
