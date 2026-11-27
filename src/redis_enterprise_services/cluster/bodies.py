from urllib.parse import urlencode

from pydantic import JsonValue, TypeAdapter, ValidationError

from redis_enterprise_services.exceptions.cluster import UnreadableClusterResponseError

STATUS_FIELD: str = "status"
ERROR_CODE_FIELD: str = "error_code"
FIELDS_QUERY_NAME: str = "fields"
FIELDS_SEPARATOR: str = ","


def parse_cluster_body[T](*, body: JsonValue, adapter: TypeAdapter[T], message_prefix: str) -> T:
    try:
        return adapter.validate_python(body)
    except ValidationError as error:
        raise UnreadableClusterResponseError(
            message=f"{message_prefix} {invalid_field_paths(error=error)}"
        ) from error


def invalid_field_paths(*, error: ValidationError) -> list[str]:
    return [".".join(str(part) for part in detail["loc"]) for detail in error.errors(include_input=False)]


def string_field(*, body: JsonValue, name: str) -> str | None:
    value: JsonValue = body.get(name) if isinstance(body, dict) else None
    return value if isinstance(value, str) else None


def required_string_field(*, body: JsonValue, name: str, missing_message: str) -> str:
    value: str | None = string_field(body=body, name=name)
    if value is None:
        raise UnreadableClusterResponseError(message=missing_message)
    return value


def fields_query_string(*, field_names: list[str]) -> str:
    return urlencode(query={FIELDS_QUERY_NAME: FIELDS_SEPARATOR.join(field_names)}, safe=FIELDS_SEPARATOR)


def list_field(*, body: JsonValue, name: str) -> list[JsonValue]:
    items: JsonValue = body.get(name) if isinstance(body, dict) else None
    return items if isinstance(items, list) else []
