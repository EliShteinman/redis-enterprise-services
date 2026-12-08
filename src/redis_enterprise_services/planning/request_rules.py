from operator import is_not_none

from redis_enterprise_services.config.defaults.database_defaults_settings import is_allowed_compression
from redis_enterprise_services.consts.redis_rules import (
    ACL_RULE_REGEX,
    CRDB_COMPRESSION_MAX,
    CRDB_COMPRESSION_MIN,
    PASSWORD_MIN_LENGTH,
)
from redis_enterprise_services.exceptions.planning import InvalidRequestValueError
from redis_enterprise_services.planning.spec.database_spec import CrdbSpec, DatabaseUserSpec


def ensure_valid_users(*, users: list[DatabaseUserSpec]) -> None:
    problems: list[str] = [
        problem for index, user in enumerate(users) for problem in user_problems(index=index, user=user)
    ]
    if problems:
        raise InvalidRequestValueError(message="; ".join(problems))


def user_problems(*, index: int, user: DatabaseUserSpec) -> list[str]:
    problems: list[str] = []
    if len(user.password) < PASSWORD_MIN_LENGTH:
        problems.append(f"users.{index}.password is shorter than {PASSWORD_MIN_LENGTH} characters")
    if not ACL_RULE_REGEX.fullmatch(user.acl_rule):
        problems.append(
            f"users.{index}.acl_rule has a word that is not part of Redis's ACL syntax, or it sets a password"
        )
    return problems


def ensure_valid_crdb(*, crdb: CrdbSpec | None) -> None:
    if crdb and is_not_none(crdb.compression) and not is_allowed_compression(compression=crdb.compression):
        raise InvalidRequestValueError(
            message=f"crdb.compression is outside {CRDB_COMPRESSION_MIN}..{CRDB_COMPRESSION_MAX}"
        )
