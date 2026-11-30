from collections.abc import Callable
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel

from redis_enterprise_services.api.rejections.rejection_error import RejectionError
from redis_enterprise_services.api.tracing import TRACE_ID_LOCATION, TRACEPARENT_LOCATION
from redis_enterprise_services.config.redis_api.redis_rules_settings import RedisRulesSettings
from redis_enterprise_services.config.service.api_settings import ApiSettings
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.enums.errors import ApiErrorCode, PublicErrorCode
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.planning.spec.database_spec import CrdbSpec, DatabaseUserSpec
from redis_enterprise_services.planning.spec.desired_user import DesiredUser

type OpenApiSchema = dict[str, Any]

INTEGER_TYPE: str = "integer"
STRING_TYPE: str = "string"


def openapi_from_config(
    *, app: FastAPI, errors: ErrorSettings, redis_rules: RedisRulesSettings, api: ApiSettings
) -> Callable[[], OpenApiSchema]:
    def openapi() -> OpenApiSchema:
        if app.openapi_schema is None:
            schema: OpenApiSchema = FastAPI.openapi(app)
            app.openapi_schema = None
            described_errors(schema=schema, errors=errors)
            described_route_rejections(schema=schema, errors=errors)
            with_redis_rules(schema=schema, rules=redis_rules)
            with_parameter_patterns(schema=schema, api=api)
            app.openapi_schema = schema
        return app.openapi_schema or {}

    return openapi


def described_errors(*, schema: OpenApiSchema, errors: ErrorSettings) -> None:
    kinds: str = errors.kinds_description()
    descriptions: dict[type[BaseModel], tuple[str, str]] = {
        PublicError: (
            errors.descriptions.public_code.format(
                meanings=errors.meanings_description(codes=PublicErrorCode)
            ),
            errors.descriptions.public_kind.format(kinds=kinds),
        ),
        RejectionError: (
            errors.descriptions.rejection_code.format(
                meanings=errors.meanings_description(codes=[*ApiErrorCode, *PublicErrorCode])
            ),
            errors.descriptions.rejection_kind.format(kinds=kinds),
        ),
    }
    for model, (code_description, kind_description) in descriptions.items():
        field_schema(schema=schema, model=model, field="code")["description"] = code_description
        field_schema(schema=schema, model=model, field="kind")["description"] = kind_description


def described_route_rejections(*, schema: OpenApiSchema, errors: ErrorSettings) -> None:
    paths: OpenApiSchema = schema.get("paths", {})
    for path, description_by_status in errors.descriptions.route_rejections.items():
        if path not in paths:
            raise ConfigurationError(
                message=f"errors.descriptions.route_rejections names {path}, which is not a route"
            )
        for operation in paths[path].values():
            responses: OpenApiSchema = operation.get("responses", {})
            for status, description in description_by_status.items():
                if str(status) not in responses:
                    raise ConfigurationError(
                        message=f"errors.descriptions.route_rejections names status {status} of {path}, "
                        "which the route does not declare"
                    )
                responses[str(status)]["description"] = description


def with_redis_rules(*, schema: OpenApiSchema, rules: RedisRulesSettings) -> None:
    password: OpenApiSchema = field_schema(schema=schema, model=DatabaseUserSpec, field="password")
    password["minLength"] = rules.password_min_length
    password["maxLength"] = rules.password_max_length
    field_schema(schema=schema, model=DatabaseUserSpec, field="acl_rule")["pattern"] = (
        rules.acl_rule_pattern()
    )
    desired_password: OpenApiSchema = typed_schema(
        schema=schema, model=DesiredUser, field="password", json_type=STRING_TYPE
    )
    desired_password["minLength"] = rules.password_min_length
    desired_password["maxLength"] = rules.password_max_length
    field_schema(schema=schema, model=DesiredUser, field="acl_rule")["pattern"] = rules.acl_rule_pattern()
    compression: OpenApiSchema = integer_schema(schema=schema, model=CrdbSpec, field="compression")
    compression["minimum"] = rules.crdb_compression_min
    compression["maximum"] = rules.crdb_compression_max
    integer_schema(schema=schema, model=NewDatabase, field="shards_count")["maximum"] = rules.shards_count_max


def with_parameter_patterns(*, schema: OpenApiSchema, api: ApiSettings) -> None:
    pattern_by_location: dict[tuple[str, str], str] = {
        TRACEPARENT_LOCATION: api.traceparent_pattern.pattern,
        TRACE_ID_LOCATION: api.trace_id_pattern.pattern,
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
        raise ConfigurationError(message=f"no route takes the parameters {sorted(unused)} of the api config")


def field_schema(*, schema: OpenApiSchema, model: type[BaseModel], field: str) -> OpenApiSchema:
    models: OpenApiSchema = schema.get("components", {}).get("schemas", {})
    if model.__name__ not in models:
        raise ConfigurationError(message=f"the OpenAPI schema has no model {model.__name__}")
    properties: OpenApiSchema = models[model.__name__].get("properties", {})
    if field not in properties:
        raise ConfigurationError(message=f"the OpenAPI schema of {model.__name__} has no field {field}")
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
    raise ConfigurationError(message=f"the OpenAPI schema of {model.__name__}.{field} is not {json_type}")
