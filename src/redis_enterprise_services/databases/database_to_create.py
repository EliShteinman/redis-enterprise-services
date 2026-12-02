from pydantic import Field

from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.models.non_empty import NonEmptyStr


class DatabaseToCreate(NewDatabase):
    default_user_password: NonEmptyStr = Field(repr=False, exclude=True)
