from collections.abc import Callable
from typing import Any

from fastapi import FastAPI

from redis_enterprise_services.api.tracing import TRACE_ID_LOCATION, TRACEPARENT_LOCATION
from redis_enterprise_services.config.redis_api.redis_rules_settings import RedisRulesSettings
from redis_enterprise_services.config.service.api_settings import ApiSettings
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.enums.errors import ApiErrorCode, PublicErrorCode

type OpenApiSchema = dict[str, Any]


def openapi_from_config(
    *, app: FastAPI, errors: ErrorSettings, redis_rules: RedisRulesSettings, api: ApiSettings
) -> Callable[[], OpenApiSchema]:
    def openapi() -> OpenApiSchema:
        if app.openapi_schema is None:
            schema: OpenApiSchema = FastAPI.openapi(app)
            described_errors(schema=schema, errors=errors)
            described_route_rejections(schema=schema, errors=errors)
            with_redis_rules(schema=schema, rules=redis_rules)
            with_parameter_patterns(schema=schema, api=api)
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


def described_route_rejections(*, schema: OpenApiSchema, errors: ErrorSettings) -> None:
    paths: OpenApiSchema = schema.get("paths", {})
    for path, description_by_status in errors.descriptions.route_rejections.items():
        for operation in paths.get(path, {}).values():
            responses: OpenApiSchema = operation.get("responses", {})
            for status, description in description_by_status.items():
                if str(status) in responses:
                    responses[str(status)]["description"] = description


def with_redis_rules(*, schema: OpenApiSchema, rules: RedisRulesSettings) -> None:
    models: OpenApiSchema = schema.get("components", {}).get("schemas", {})
    user: OpenApiSchema | None = models.get("DatabaseUserSpec")
    if user is not None:
        user["properties"]["password"]["minLength"] = rules.password_min_length
        user["properties"]["acl_rule"]["pattern"] = rules.acl_rule_pattern()
    crdb: OpenApiSchema | None = models.get("CrdbSpec")
    if crdb is not None:
        compression: OpenApiSchema = crdb["properties"]["compression"]["anyOf"][0]
        compression["minimum"] = rules.crdb_compression_min
        compression["maximum"] = rules.crdb_compression_max
    database: OpenApiSchema | None = models.get("NewDatabase")
    if database is not None:
        database["properties"]["shards_count"]["anyOf"][0]["maximum"] = rules.shards_count_max


def with_parameter_patterns(*, schema: OpenApiSchema, api: ApiSettings) -> None:
    pattern_by_location: dict[tuple[str, str], str] = {
        TRACEPARENT_LOCATION: api.traceparent_pattern.pattern,
        TRACE_ID_LOCATION: api.trace_id_pattern.pattern,
    }
    for path_item in schema.get("paths", {}).values():
        for operation in path_item.values():
            for parameter in operation.get("parameters", []):
                pattern: str | None = pattern_by_location.get((parameter["in"], parameter["name"]))
                if pattern is not None:
                    parameter["schema"]["pattern"] = pattern
