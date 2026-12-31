from pydantic import BaseModel, JsonValue


def json_value_of(*, model: BaseModel, field: str) -> JsonValue:
    return model.model_dump(mode="json", include={field})[field]
