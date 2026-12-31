import logging

from redis_enterprise_services.consts.redis_names import ACL_AND_ROLE_NAME_LIMIT, USER_NAME_LIMIT
from redis_enterprise_services.exceptions.planning import InvalidNameError
from redis_enterprise_services.models.name_limit import NameLimit
from redis_enterprise_services.planning.site import SINGLE_SITE_KEYS
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec
from redis_enterprise_services.planning.user_resources import UserResourceNaming, resources_of_named_users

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


def ensure_valid_spec_user_names(*, spec: DatabaseSpec, resource_naming: UserResourceNaming) -> None:
    ensure_valid_database_user_names(
        database_name=spec.database.name,
        user_names=[user.name for user in spec.users],
        resource_naming=resource_naming,
    )


def ensure_valid_database_user_names(
    *, database_name: str, user_names: list[str], resource_naming: UserResourceNaming
) -> None:
    for resources in resources_of_named_users(
        resource_naming=resource_naming,
        database_name=database_name,
        user_names=user_names,
        keys=SINGLE_SITE_KEYS,
    ):
        ensure_valid_name(name=resources.user.name, limit=USER_NAME_LIMIT)
        for derived in (resources.acl, resources.role):
            ensure_valid_name(name=derived.name, limit=ACL_AND_ROLE_NAME_LIMIT)
