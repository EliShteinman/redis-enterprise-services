from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.consts.resource_apis import ROLE_DATABASE_RESOURCE_TYPE
from redis_enterprise_services.enums.cluster import RoleManagement


class RoleDatabaseScope(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    resource_type: str = Field(default=ROLE_DATABASE_RESOURCE_TYPE, serialization_alias="type")
    database_uids: list[str] = Field(serialization_alias="uids")


class RoleCreationBody(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    name: str
    management: RoleManagement
    database_scopes: list[RoleDatabaseScope] = Field(serialization_alias="resources")
