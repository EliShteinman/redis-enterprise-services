from typing import Literal

from pydantic import Field, JsonValue, SecretStr

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.config.redis_api.redis_api_settings import DatabaseTag
from redis_enterprise_services.databases.new_database import NewDatabase


class DatabaseCreationBody(NewDatabase):
    default_user: Literal[True] = True
    tags: list[DatabaseTag]
    authentication_redis_pass: str = Field(repr=False)


class DatabaseCreationBodyBuilder:
    def __init__(
        self, *, default_user_password_by_api_url: dict[str, SecretStr], default_tags: list[DatabaseTag]
    ) -> None:
        self._default_user_password_by_api_url: dict[str, SecretStr] = default_user_password_by_api_url
        self._default_tags: list[DatabaseTag] = default_tags

    def __call__(self, *, spec: NewDatabase, cluster: ClusterAddress) -> dict[str, JsonValue]:
        return DatabaseCreationBody(
            **spec.model_dump(),
            tags=self._default_tags,
            authentication_redis_pass=self._default_user_password_by_api_url[
                cluster.api_url
            ].get_secret_value(),
        ).model_dump(exclude_none=True)
