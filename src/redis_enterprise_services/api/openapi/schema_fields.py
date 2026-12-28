from typing import Any

from pydantic import BaseModel

from redis_enterprise_services.exceptions.contract import OpenApiContractMismatchError

type OpenApiSchema = dict[str, Any]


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
