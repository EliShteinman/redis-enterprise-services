from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.models.redis_version import release_of


def is_on_version(*, database: DatabaseFields, version: str) -> bool:
    return bool(database.version) and release_of(version=database.version) == release_of(version=version)
