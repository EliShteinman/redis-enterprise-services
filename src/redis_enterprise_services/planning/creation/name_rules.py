import logging

from redis_enterprise_services.config.redis_api.redis_names_settings import NameLimit, RedisNamesSettings
from redis_enterprise_services.exceptions.planning import InvalidNameError
from redis_enterprise_services.planning.planned import UserResourceNaming, UserResources, user_resources
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec

logger: logging.Logger = logging.getLogger(name=__name__)


def name_violations(*, name: str, limit: NameLimit) -> list[str]:
    violations: list[str] = []
    if not limit.pattern.fullmatch(name):
        violations.append(f"pattern: {name} does not match {limit.pattern.pattern}")
    if len(name) > limit.max_length:
        violations.append(f"max_length: {name} is longer than {limit.max_length} characters")
    return violations


def ensure_valid_name(*, name: str, limit: NameLimit) -> None:
    violations: list[str] = name_violations(name=name, limit=limit)
    if violations:
        message: str = "; ".join(violations)
        logger.warning(msg=message)
        raise InvalidNameError(message=message)


def ensure_valid_spec_user_names(
    *, spec: DatabaseSpec, naming: UserResourceNaming, redis_names: RedisNamesSettings
) -> None:
    ensure_valid_database_user_names(
        database_name=spec.database.name,
        user_names=[user.name for user in spec.users],
        naming=naming,
        redis_names=redis_names,
    )


def ensure_valid_database_user_names(
    *, database_name: str, user_names: list[str], naming: UserResourceNaming, redis_names: RedisNamesSettings
) -> None:
    for user_name in user_names:
        resources: UserResources = user_resources(
            naming=naming, database_name=database_name, user_name=user_name
        )
        ensure_valid_name(name=resources.user.name, limit=redis_names.user)
        for derived in (resources.acl, resources.role):
            ensure_valid_name(name=derived.name, limit=redis_names.acl_and_role)
