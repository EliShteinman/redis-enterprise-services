from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.database_creation_body import DatabaseCreationBody
from redis_enterprise_services.models.database_tag import DatabaseTag


class DatabaseCreationBodyBuilder:
    def __init__(self, *, default_tags: list[DatabaseTag]) -> None:
        self._default_tags: list[DatabaseTag] = default_tags

    def __call__(self, *, spec: DatabaseToCreate) -> DatabaseCreationBody:
        return DatabaseCreationBody(
            **spec.model_dump(), default_user_password=spec.default_user_password, tags=self._default_tags
        )
