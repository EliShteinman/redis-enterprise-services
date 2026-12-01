from redis_enterprise_services.config.redis_api.redis_names_settings import NameLimit, RedisNamesSettings
from redis_enterprise_services.config.redis_api.redis_rules_settings import RedisRulesSettings
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.exceptions.planning import InvalidRequestValueError
from redis_enterprise_services.planning.creation.name_rules import (
    ensure_valid_database_user_names,
    ensure_valid_name,
    ensure_valid_spec_user_names,
)
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_spec import CrdbSpec, DatabaseSpec, DatabaseUserSpec
from redis_enterprise_services.planning.spec.desired_user import DesiredUser


def ensure_valid_users(*, users: list[DatabaseUserSpec], rules: RedisRulesSettings) -> None:
    problems: list[str] = [
        problem
        for index, user in enumerate(users)
        for problem in user_problems(index=index, user=user, rules=rules)
    ]
    if problems:
        raise InvalidRequestValueError(message="; ".join(problems))


def user_problems(*, index: int, user: DatabaseUserSpec, rules: RedisRulesSettings) -> list[str]:
    problems: list[str] = []
    if len(user.password) < rules.password_min_length:
        problems.append(f"users.{index}.password is shorter than {rules.password_min_length} characters")
    if len(user.password) > rules.password_max_length:
        problems.append(f"users.{index}.password is longer than {rules.password_max_length} characters")
    return problems + acl_rule_problems(index=index, acl_rule=user.acl_rule, rules=rules)


def acl_rule_problems(*, index: int, acl_rule: str, rules: RedisRulesSettings) -> list[str]:
    if rules.acl_rule_regex().fullmatch(acl_rule) is None:
        return [
            f"users.{index}.acl_rule has a word that is not part of Redis's ACL syntax, or it sets a password"
        ]
    return []


def ensure_valid_desired_users(*, users: list[DesiredUser], rules: RedisRulesSettings) -> None:
    problems: list[str] = [
        problem
        for index, user in enumerate(users)
        for problem in desired_user_problems(index=index, user=user, rules=rules)
    ]
    if problems:
        raise InvalidRequestValueError(message="; ".join(problems))


def desired_user_problems(*, index: int, user: DesiredUser, rules: RedisRulesSettings) -> list[str]:
    problems: list[str] = acl_rule_problems(index=index, acl_rule=user.acl_rule, rules=rules)
    if user.password is None:
        return problems
    if len(user.password) < rules.password_min_length:
        problems.append(f"users.{index}.password is shorter than {rules.password_min_length} characters")
    if len(user.password) > rules.password_max_length:
        problems.append(f"users.{index}.password is longer than {rules.password_max_length} characters")
    return problems


def ensure_valid_crdb(*, crdb: CrdbSpec | None, rules: RedisRulesSettings) -> None:
    if crdb is None or crdb.compression is None or rules.compression_is_allowed(compression=crdb.compression):
        return
    raise InvalidRequestValueError(
        message=f"crdb.compression is outside {rules.crdb_compression_min}..{rules.crdb_compression_max}"
    )


def ensure_valid_database(*, database: NewDatabase, rules: RedisRulesSettings) -> None:
    if database.shards_count is not None and database.shards_count > rules.shards_count_max:
        raise InvalidRequestValueError(message=f"database.shards_count is above {rules.shards_count_max}")


class SpecRules:
    def __init__(
        self,
        *,
        database_name_limit: NameLimit,
        resource_naming: UserResourceNaming,
        redis_names: RedisNamesSettings,
        redis_rules: RedisRulesSettings,
    ) -> None:
        self._database_name_limit: NameLimit = database_name_limit
        self._resource_naming: UserResourceNaming = resource_naming
        self._redis_names: RedisNamesSettings = redis_names
        self.redis_rules: RedisRulesSettings = redis_rules

    def ensure_valid(self, *, spec: DatabaseSpec) -> None:
        ensure_valid_name(name=spec.database.name, limit=self._database_name_limit)
        ensure_valid_spec_user_names(spec=spec, naming=self._resource_naming, redis_names=self._redis_names)
        ensure_valid_database(database=spec.database, rules=self.redis_rules)
        ensure_valid_users(users=spec.users, rules=self.redis_rules)


class DesiredUsersRules:
    def __init__(
        self,
        *,
        resource_naming: UserResourceNaming,
        redis_names: RedisNamesSettings,
        redis_rules: RedisRulesSettings,
    ) -> None:
        self._resource_naming: UserResourceNaming = resource_naming
        self._redis_names: RedisNamesSettings = redis_names
        self._redis_rules: RedisRulesSettings = redis_rules

    def ensure_valid(self, *, database_name: str, users: list[DesiredUser], added_names: list[str]) -> None:
        ensure_valid_database_user_names(
            database_name=database_name,
            user_names=added_names,
            naming=self._resource_naming,
            redis_names=self._redis_names,
        )
        ensure_valid_desired_users(users=users, rules=self._redis_rules)
