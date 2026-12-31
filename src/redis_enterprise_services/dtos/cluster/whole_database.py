from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.models.non_empty import NonEmptyList, NonEmptyStr
from redis_enterprise_services.models.stored_database_settings import StoredDatabaseSettings


class WholeDatabaseEndpoint(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, hide_input_in_errors=True)

    dns_name: NonEmptyStr
    port: int
    addr: NonEmptyList[str]


class WholeDatabase(StoredDatabaseSettings):
    uid: int
    status: str
    endpoints: NonEmptyList[WholeDatabaseEndpoint]
    authentication_redis_pass: str | None = Field(default=None, repr=False)
