from typing import Annotated, ClassVar, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, JsonValue, model_validator


def text_or_none(value: object) -> str | None:
    return value if isinstance(value, str) else None


type TextOrNone = Annotated[str | None, BeforeValidator(text_or_none)]


class ClusterAnswer(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow", hide_input_in_errors=True)

    @model_validator(mode="before")
    @classmethod
    def read_a_non_object_as_empty(cls, data: JsonValue | Self) -> dict[str, JsonValue] | Self:
        return data if isinstance(data, dict | cls) else {}


class ClusterErrorAnswer(ClusterAnswer):
    error_code: TextOrNone = None


class ClusterAction(ClusterAnswer):
    status: str
