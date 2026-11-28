from collections.abc import Callable
from typing import Any

from fastapi import FastAPI

from redis_enterprise_services.config.error_settings import ErrorSettings
from redis_enterprise_services.config.redis_rules_settings import RedisRulesSettings
from redis_enterprise_services.config.service_config import ServiceConfig
from redis_enterprise_services.enums.errors import ApiErrorCode, PublicErrorCode

type OpenApiSchema = dict[str, Any]


def openapi_from_config(*, app: FastAPI, config: ServiceConfig) -> Callable[[], OpenApiSchema]:
    def openapi() -> OpenApiSchema:
        if app.openapi_schema is None:
            schema: OpenApiSchema = FastAPI.openapi(app)
            described_errors(schema=schema, errors=config.errors)
            described_route_rejections(schema=schema, errors=config.errors)
            with_redis_rules(schema=schema, rules=config.redis_rules)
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
