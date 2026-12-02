from typing import Annotated

from pydantic import Field, SecretStr

type NonEmptyStr = Annotated[str, Field(min_length=1)]
type NonEmptySecret = Annotated[SecretStr, Field(min_length=1)]
type NonEmptyList[T] = Annotated[list[T], Field(min_length=1)]
type NonEmptyMap[K, V] = Annotated[dict[K, V], Field(min_length=1)]
