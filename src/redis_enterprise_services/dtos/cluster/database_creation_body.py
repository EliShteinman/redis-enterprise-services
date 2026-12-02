from typing import Literal

from pydantic import Field, PositiveInt

from redis_enterprise_services.models.database_tag import DatabaseTag
from redis_enterprise_services.models.database_values import DatabaseValues


class DatabaseCreationBody(DatabaseValues):
    name: str
    memory_size: PositiveInt
    default_user: Literal[True] = True
    tags: list[DatabaseTag]
    default_user_password: str = Field(repr=False, serialization_alias="authentication_redis_pass")
