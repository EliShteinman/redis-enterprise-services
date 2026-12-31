from pydantic import BaseModel


class SupportedDatabaseVersion(BaseModel):
    redis_version: str | None = None


class ClusterNode(BaseModel):
    supported_database_versions: list[SupportedDatabaseVersion]
