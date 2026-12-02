from pydantic import Field

from redis_enterprise_services.databases.new_database import NewDatabase


class DatabaseToCreate(NewDatabase):
    default_user_password: str = Field(repr=False)
