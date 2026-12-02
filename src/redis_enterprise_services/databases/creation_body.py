from pydantic import JsonValue, SecretStr

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.dtos.cluster.database_creation_body import DatabaseCreationBody
from redis_enterprise_services.models.database_tag import DatabaseTag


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
            default_user_password=self._default_user_password_by_api_url[cluster.api_url].get_secret_value(),
        ).model_dump(mode="json", by_alias=True, exclude_none=True)
