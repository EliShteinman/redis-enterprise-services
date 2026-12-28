from pydantic import BaseModel, Field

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

    def without_system_tag_marks(self) -> CrdbDatabaseConfig:
        if not self.tags:
            return self
        unmarked: list[CrdbTag] = [tag.model_copy(update={"is_system": None}) for tag in self.tags]
        return self.model_copy(update={"tags": unmarked})


class CrdbDatabaseToCreate(CrdbDatabaseConfig, extra="forbid"):
    authentication_redis_pass: str = Field(repr=False)
