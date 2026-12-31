from pydantic import BaseModel, Field

from redis_enterprise_services.dtos.cluster.database_creation_body import DatabaseCreationBody
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields


class CrdbTag(BaseModel, frozen=True, validate_by_name=True, validate_by_alias=True):
    key: str
    value: str
    is_system: bool | None = Field(default=None, validation_alias="isSystem", serialization_alias="isSystem")


class CrdbModule(BaseModel, frozen=True):
    module_name: str
    module_args: str | None = None
    module_id: str | None = None
    semantic_version: str | None = None


class CrdbDatabaseConfig(DatabaseFields):
    default_user: bool | None = None
    tags: list[CrdbTag] | None = None
    port: int | None = None
    tls_mode: str | None = None
    module_list: list[CrdbModule] | None = None

    @classmethod
    def sent_in(cls, *, body: DatabaseCreationBody) -> CrdbDatabaseConfig:
        config: CrdbDatabaseConfig = cls.model_validate(
            obj=body.model_dump(mode="json", by_alias=True, exclude_none=True)
        )
        return config.without_password()

    def without_password(self) -> CrdbDatabaseConfig:
        return self.without(names=["authentication_redis_pass"])

    def without_system_tag_marks(self) -> CrdbDatabaseConfig:
        if not self.tags:
            return self
        unmarked: list[CrdbTag] = [tag.model_copy(update={"is_system": None}) for tag in self.tags]
        return self.model_copy(update={"tags": unmarked})
