from operator import is_none

from redis_enterprise_services.config.defaults.request_limits_settings import RequestLimitsSettings
from redis_enterprise_services.consts.redis_rules import (
    ACL_RULE_REGEX,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
)
from redis_enterprise_services.exceptions.planning import InvalidRequestValueError
from redis_enterprise_services.models.name_limit import NameLimit
from redis_enterprise_services.planning.creation.name_rules import (
    ensure_valid_database_user_names,
    ensure_valid_name,
    ensure_valid_spec_user_names,
)
from redis_enterprise_services.planning.database_size_limits import DatabaseSizeLimits
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec, DatabaseUserSpec
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.user_resources import UserResourceNaming


def ensure_valid_users(*, users: list[DatabaseUserSpec], acl_rule_max_length: int) -> None:
    problems: list[str] = [
        problem
        for index, user in enumerate(users)
        for problem in user_problems(index=index, user=user, acl_rule_max_length=acl_rule_max_length)
    ]
    if problems:
        raise InvalidRequestValueError(message="; ".join(problems))


def user_problems(*, index: int, user: DatabaseUserSpec, acl_rule_max_length: int) -> list[str]:
    return password_problems(index=index, password=user.password) + acl_rule_problems(
        index=index, acl_rule=user.acl_rule, max_length=acl_rule_max_length
    )


def password_problems(*, index: int, password: str) -> list[str]:
    problems: list[str] = []
    if len(password) < PASSWORD_MIN_LENGTH:
        problems.append(f"users.{index}.password is shorter than {PASSWORD_MIN_LENGTH} characters")
    if len(password) > PASSWORD_MAX_LENGTH:
        problems.append(f"users.{index}.password is longer than {PASSWORD_MAX_LENGTH} characters")
    return problems


def acl_rule_problems(*, index: int, acl_rule: str, max_length: int) -> list[str]:
    if len(acl_rule) > max_length:
        return [f"users.{index}.acl_rule is longer than {max_length} characters"]
    if ACL_RULE_REGEX.fullmatch(acl_rule):
        return []
    return [
        f"users.{index}.acl_rule has a word that is not part of Redis's ACL syntax, or it sets a password"
    ]


def ensure_valid_desired_users(*, users: list[DesiredUser], acl_rule_max_length: int) -> None:
    problems: list[str] = [
        problem
        for index, user in enumerate(users)
        for problem in desired_user_problems(index=index, user=user, acl_rule_max_length=acl_rule_max_length)
    ]
    if problems:
        raise InvalidRequestValueError(message="; ".join(problems))


def desired_user_problems(*, index: int, user: DesiredUser, acl_rule_max_length: int) -> list[str]:
    problems: list[str] = acl_rule_problems(
        index=index, acl_rule=user.acl_rule, max_length=acl_rule_max_length
    )
    if is_none(user.password):
        return problems
    return problems + password_problems(index=index, password=user.password)


class SpecRules:
    def __init__(
        self,
        *,
        database_name_limit: NameLimit,
        resource_naming: UserResourceNaming,
        limits: RequestLimitsSettings,
    ) -> None:
        self._acl_rule_max_length: int = limits.acl_rule_max_length
        self._size_limits: DatabaseSizeLimits = DatabaseSizeLimits(limits=limits)
        self._database_name_limit: NameLimit = database_name_limit
        self._resource_naming: UserResourceNaming = resource_naming

    def ensure_valid(self, *, spec: DatabaseSpec) -> None:
        ensure_valid_name(name=spec.database.name, limit=self._database_name_limit)
        ensure_valid_spec_user_names(spec=spec, resource_naming=self._resource_naming)
        ensure_valid_users(users=spec.users, acl_rule_max_length=self._acl_rule_max_length)
        self._size_limits.ensure_within(
            memory_size=spec.database.memory_size, shards_count=spec.database.shards_count
        )


class DesiredUsersRules:
    def __init__(self, *, resource_naming: UserResourceNaming, limits: RequestLimitsSettings) -> None:
        self._acl_rule_max_length: int = limits.acl_rule_max_length
        self._resource_naming: UserResourceNaming = resource_naming

    def ensure_valid(self, *, database_name: str, users: list[DesiredUser], added_names: list[str]) -> None:
        ensure_valid_database_user_names(
            database_name=database_name, user_names=added_names, resource_naming=self._resource_naming
        )
        ensure_valid_desired_users(users=users, acl_rule_max_length=self._acl_rule_max_length)
