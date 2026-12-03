import re

from redis_enterprise_services.config.defaults.database_defaults_settings import is_allowed_compression
from redis_enterprise_services.consts.redis_rules import (
    ACL_SELECTOR_WORDS,
    ACL_USER_FLAGS,
    CRDB_COMPRESSION_MAX,
    CRDB_COMPRESSION_MIN,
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
from redis_enterprise_services.planning.spec.database_spec import CrdbSpec, DatabaseSpec, DatabaseUserSpec
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.user_resources import UserResourceNaming

SELECTOR_WORD: str = "(?:" + "|".join(ACL_SELECTOR_WORDS) + ")"
RULE_WORD: str = f"(?:{SELECTOR_WORD}|(?:{'|'.join(ACL_USER_FLAGS)}))"
SELECTOR: str = rf"\(\s*{SELECTOR_WORD}(?:\s+{SELECTOR_WORD})*\s*\)"
RULE_ITEM: str = f"(?:{RULE_WORD}|{SELECTOR})"
ACL_RULE_REGEX: re.Pattern[str] = re.compile(rf"^\s*{RULE_ITEM}(?:\s+{RULE_ITEM})*\s*$")


def ensure_valid_users(*, users: list[DatabaseUserSpec]) -> None:
    problems: list[str] = [
        problem for index, user in enumerate(users) for problem in user_problems(index=index, user=user)
    ]
    if problems:
        raise InvalidRequestValueError(message="; ".join(problems))


def user_problems(*, index: int, user: DatabaseUserSpec) -> list[str]:
    return password_problems(index=index, password=user.password) + acl_rule_problems(
        index=index, acl_rule=user.acl_rule
    )


def password_problems(*, index: int, password: str) -> list[str]:
    problems: list[str] = []
    if len(password) < PASSWORD_MIN_LENGTH:
        problems.append(f"users.{index}.password is shorter than {PASSWORD_MIN_LENGTH} characters")
    if len(password) > PASSWORD_MAX_LENGTH:
        problems.append(f"users.{index}.password is longer than {PASSWORD_MAX_LENGTH} characters")
    return problems


def acl_rule_problems(*, index: int, acl_rule: str) -> list[str]:
    if ACL_RULE_REGEX.fullmatch(acl_rule) is None:
        return [
            f"users.{index}.acl_rule has a word that is not part of Redis's ACL syntax, or it sets a password"
        ]
    return []


def ensure_valid_desired_users(*, users: list[DesiredUser]) -> None:
    problems: list[str] = [
        problem
        for index, user in enumerate(users)
        for problem in desired_user_problems(index=index, user=user)
    ]
    if problems:
        raise InvalidRequestValueError(message="; ".join(problems))


def desired_user_problems(*, index: int, user: DesiredUser) -> list[str]:
    problems: list[str] = acl_rule_problems(index=index, acl_rule=user.acl_rule)
    if user.password is None:
        return problems
    return problems + password_problems(index=index, password=user.password)


def ensure_valid_crdb(*, crdb: CrdbSpec | None) -> None:
    if crdb is None or crdb.compression is None or is_allowed_compression(compression=crdb.compression):
        return
    raise InvalidRequestValueError(
        message=f"crdb.compression is outside {CRDB_COMPRESSION_MIN}..{CRDB_COMPRESSION_MAX}"
    )


class SpecRules:
    def __init__(self, *, database_name_limit: NameLimit, resource_naming: UserResourceNaming) -> None:
        self._database_name_limit: NameLimit = database_name_limit
        self._resource_naming: UserResourceNaming = resource_naming

    def ensure_valid(self, *, spec: DatabaseSpec) -> None:
        ensure_valid_name(name=spec.database.name, limit=self._database_name_limit)
        ensure_valid_spec_user_names(spec=spec, naming=self._resource_naming)
        ensure_valid_users(users=spec.users)


class DesiredUsersRules:
    def __init__(self, *, resource_naming: UserResourceNaming) -> None:
        self._resource_naming: UserResourceNaming = resource_naming

    def ensure_valid(self, *, database_name: str, users: list[DesiredUser], added_names: list[str]) -> None:
        ensure_valid_database_user_names(
            database_name=database_name, user_names=added_names, naming=self._resource_naming
        )
        ensure_valid_desired_users(users=users)
