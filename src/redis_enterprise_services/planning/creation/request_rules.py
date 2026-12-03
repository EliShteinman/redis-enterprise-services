import re

from redis_enterprise_services.config.defaults.database_defaults_settings import is_allowed_compression
from redis_enterprise_services.consts.redis_rules import (
    ACL_SELECTOR_WORDS,
    ACL_USER_FLAGS,
    CRDB_COMPRESSION_MAX,
    CRDB_COMPRESSION_MIN,
    PASSWORD_MIN_LENGTH,
)
from redis_enterprise_services.exceptions.planning import InvalidRequestValueError
from redis_enterprise_services.models.name_limit import NameLimit
from redis_enterprise_services.planning.creation.name_rules import (
    ensure_valid_name,
    ensure_valid_spec_user_names,
)
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_spec import CrdbSpec, DatabaseSpec, DatabaseUserSpec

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
    problems: list[str] = []
    if len(user.password) < PASSWORD_MIN_LENGTH:
        problems.append(f"users.{index}.password is shorter than {PASSWORD_MIN_LENGTH} characters")
    if ACL_RULE_REGEX.fullmatch(user.acl_rule) is None:
        problems.append(
            f"users.{index}.acl_rule has a word that is not part of Redis's ACL syntax, or it sets a password"
        )
    return problems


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
