import re
from collections.abc import Callable, Iterable, Iterator
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel

from redis_enterprise_services.api.rejections.rejection_error import RejectionError
from redis_enterprise_services.config.defaults.request_limits_settings import RequestLimitsSettings
from redis_enterprise_services.consts.error_descriptions import (
    CODE_DESCRIPTION,
    PUBLIC_KIND_DESCRIPTION,
    REJECTION_KIND_DESCRIPTION,
    ROUTE_REJECTION_DESCRIPTIONS,
)
from redis_enterprise_services.consts.errors import ERROR_CODE_RULES, ERROR_KIND_MEANINGS
from redis_enterprise_services.consts.openapi import INTEGER_TYPE, STRING_TYPE
from redis_enterprise_services.consts.redis_rules import (
    ACL_RULE_REGEX,
    ACL_WORD_SEPARATOR,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
)
from redis_enterprise_services.consts.trace_formats import (
    TRACE_ID_LOCATION,
    TRACE_ID_PATTERN,
    TRACEPARENT_LOCATION,
    TRACEPARENT_PATTERN,
)
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.enums.errors import ApiErrorCode, ErrorCode, PublicErrorCode
from redis_enterprise_services.exceptions.contract import OpenApiContractMismatchError
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.planning.spec.crdb_changes import CrdbChanges
from redis_enterprise_services.planning.spec.database_changes import DatabaseChanges
from redis_enterprise_services.planning.spec.database_spec import DatabaseUserSpec
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.update.requests.update_crdb_password_request import (
    UpdateCrdbPasswordRequest,
)
from redis_enterprise_services.update.requests.update_database_password_request import (
    UpdateDatabasePasswordRequest,
)

type OpenApiSchema = dict[str, Any]


def openapi_with_contract_details(
    *, app: FastAPI, limits: RequestLimitsSettings
) -> Callable[[], OpenApiSchema]:
    def openapi() -> OpenApiSchema:
        if not app.openapi_schema:
            app.openapi_schema = contract_schema(app=app, limits=limits)
        return app.openapi_schema

    return openapi


def contract_schema(*, app: FastAPI, limits: RequestLimitsSettings) -> OpenApiSchema:
    schema: OpenApiSchema = uncached_fastapi_schema(app=app)
    describe_errors(schema=schema)
    describe_route_rejections(schema=schema)
    add_redis_rules(schema=schema)
    add_request_limits(schema=schema, limits=limits)
    add_parameter_patterns(schema=schema)
    return schema


def uncached_fastapi_schema(*, app: FastAPI) -> OpenApiSchema:
    schema: OpenApiSchema = FastAPI.openapi(app)
    app.openapi_schema = None
    return schema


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


def add_redis_rules(*, schema: OpenApiSchema) -> None:
    add_password_lengths(password=field_schema(schema=schema, model=DatabaseUserSpec, field="password"))
    field_schema(schema=schema, model=DatabaseUserSpec, field="acl_rule")["pattern"] = ACL_RULE_REGEX.pattern
    add_password_lengths(
        password=typed_schema(schema=schema, model=DesiredUser, field="password", json_type=STRING_TYPE)
    )
    field_schema(schema=schema, model=DesiredUser, field="acl_rule")["pattern"] = ACL_RULE_REGEX.pattern


def add_password_lengths(*, password: OpenApiSchema) -> None:
    password["minLength"] = PASSWORD_MIN_LENGTH
    password["maxLength"] = PASSWORD_MAX_LENGTH


def add_request_limits(*, schema: OpenApiSchema, limits: RequestLimitsSettings) -> None:
    for model in (DatabaseUserSpec, DesiredUser):
        acl_rule: OpenApiSchema = field_schema(schema=schema, model=model, field="acl_rule")
        acl_rule["maxLength"] = limits.acl_rule_max_length
        acl_rule["allOf"] = [{"pattern": allowed_characters_pattern(symbols=limits.acl_rule_symbols)}]
        acl_rule["description"] = (
            f"{acl_rule['description']} The configured symbols: {limits.acl_rule_symbols}"
        )
    for model in (UpdateDatabasePasswordRequest, UpdateCrdbPasswordRequest):
        password: OpenApiSchema = field_schema(schema=schema, model=model, field="password")
        password["minLength"] = PASSWORD_MIN_LENGTH
        password["maxLength"] = limits.default_user_password_max_length
    maximum_by_field: dict[str, int] = {
        "memory_size": limits.memory_size_max,
        "shards_count": limits.shards_count_max,
    }
    for model in (NewDatabase, DatabaseChanges, CrdbChanges):
        for field, maximum in maximum_by_field.items():
            typed_schema(schema=schema, model=model, field=field, json_type=INTEGER_TYPE)["maximum"] = maximum


def allowed_characters_pattern(*, symbols: str) -> str:
    escaped_symbols: str = re.sub(pattern=r"([\\\]^-])", repl=r"\\\1", string=symbols)
    return f"^[A-Za-z0-9{ACL_WORD_SEPARATOR}{escaped_symbols}]+$"


def add_parameter_patterns(*, schema: OpenApiSchema) -> None:
    pattern_by_location: dict[tuple[str, str], str] = {
        TRACEPARENT_LOCATION: TRACEPARENT_PATTERN.pattern,
        TRACE_ID_LOCATION: TRACE_ID_PATTERN.pattern,
    }
    patterned: set[tuple[str, str]] = set()
    for parameter in all_parameters(schema=schema):
        location: tuple[str, str] = (parameter["in"], parameter["name"])
        if location in pattern_by_location:
            parameter["schema"]["pattern"] = pattern_by_location[location]
            patterned.add(location)
    unused: set[tuple[str, str]] = set(pattern_by_location) - patterned
    if unused:
        raise OpenApiContractMismatchError(message=f"no route takes the parameters {sorted(unused)}")


def all_parameters(*, schema: OpenApiSchema) -> Iterator[OpenApiSchema]:
    for path_item in schema.get("paths", {}).values():
        for operation in path_item.values():
            yield from operation.get("parameters", [])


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
