from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.enums.database import DatabaseKind


class DatabaseKindDefaults(BaseModel):
    model_config = ConfigDict(extra="forbid")

    database: dict[str, JsonValue]
    persistence_values: dict[str, dict[str, JsonValue]]
    sharding_values: dict[str, JsonValue]


class CrdbCreationSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    causal_consistency: bool
    encryption: bool
    compression: int = Field(ge=0, le=6)


class ActiveActiveDefaults(DatabaseKindDefaults):
    crdb: CrdbCreationSettings


class DatabaseDefaultsSettings(TopicSettings):
    section: ClassVar[str] = "database_defaults"
    model_config = topic_config(section=section)

    single_site: DatabaseKindDefaults
    active_active: ActiveActiveDefaults

    def of_kind(self, *, kind: DatabaseKind) -> DatabaseKindDefaults:
        return self.active_active if kind is DatabaseKind.ACTIVE_ACTIVE else self.single_site
