from collections.abc import Callable, Iterator

from fastapi import FastAPI

from redis_enterprise_services.api.openapi.error_descriptions import (
    describe_errors,
    describe_route_rejections,
)
from redis_enterprise_services.api.openapi.schema_fields import OpenApiSchema
from redis_enterprise_services.api.openapi.value_limits import add_redis_rules, add_request_limits
from redis_enterprise_services.config.defaults.request_limits_settings import RequestLimitsSettings
from redis_enterprise_services.consts.trace_formats import (
    TRACE_ID_LOCATION,
    TRACE_ID_PATTERN,
    TRACEPARENT_LOCATION,
    TRACEPARENT_PATTERN,
)
from redis_enterprise_services.exceptions.contract import OpenApiContractMismatchError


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
