from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.models.redis_version import release_of


def is_on_version(*, database: DatabaseFields, version: str) -> bool:
    return is_same_release(held=database.version, version=version)


def is_moving_to_version(*, database: DatabaseFields, version: str) -> bool:
    return is_same_release(held=database.redis_version, version=version)


def is_untouched_by_upgrade(*, database: DatabaseFields, version: str) -> bool:
    return not (
        is_on_version(database=database, version=version)
        or is_moving_to_version(database=database, version=version)
    )


def is_same_release(*, held: str | None, version: str) -> bool:
    return bool(held) and release_of(version=held) == release_of(version=version)
