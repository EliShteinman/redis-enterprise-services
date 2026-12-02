from typing import Annotated, TypeVar

from pydantic import Field, SecretStr

Item = TypeVar("Item")
Key = TypeVar("Key")
Value = TypeVar("Value")

NonEmptyStr = Annotated[str, Field(min_length=1)]
NonEmptySecret = Annotated[SecretStr, Field(min_length=1)]
NonEmptyList = Annotated[list[Item], Field(min_length=1)]
NonEmptyMap = Annotated[dict[Key, Value], Field(min_length=1)]
