import pytest

from redis_enterprise_services.config.redis_api.redis_rules_settings import RedisRulesSettings
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.exceptions.planning import InvalidRequestValueError
from redis_enterprise_services.planning.creation.request_rules import (
    ensure_valid_crdb,
    ensure_valid_database,
    ensure_valid_desired_users,
    ensure_valid_users,
)
from redis_enterprise_services.planning.spec.database_spec import CrdbSpec, DatabaseUserSpec
from redis_enterprise_services.planning.spec.desired_user import DesiredUser

ACCEPTED_BY_REDIS: list[str] = [
    "+@all ~*",
    "+@all -@dangerous ~*",
    "+get +set ~orders:*",
    "+config|get ~*",
    "%R~cache:* %W~log:*",
    "%RW~x:*",
    "allkeys allcommands",
    "nocommands",
    "+@all ~* &*",
    "+@all ~a[bc]*",
    "+@all",
    "~*",
    "+@all  ~*",
    " +@all ~* ",
    "+@all ~",
    "on +@all ~*",
    "(+get ~a*)",
    "+@all ~* (+set ~b*)",
    "+@all\t~*",
    "%WR~x",
    "%r~x",
    "%rw~x",
]
REFUSED_BY_REDIS: list[str] = ["", "@all ~*", "+@all *", "%~x", "%R~", "(on +get ~a*)"]
REFUSED_AS_PASSWORD_SETTINGS: list[str] = [">secret +@all ~*", "nopass +@all ~*"]


@pytest.fixture
def rules() -> RedisRulesSettings:
    return RedisRulesSettings.load()


VALID_PASSWORD: str = "S3cure-Passw0rd"


def check(*, rules: RedisRulesSettings, acl_rule: str = "+@all ~*", password: str = VALID_PASSWORD) -> None:
    ensure_valid_users(
        users=[DatabaseUserSpec(name="app", password=password, acl_rule=acl_rule)], rules=rules
    )


@pytest.mark.parametrize(argnames="acl_rule", argvalues=ACCEPTED_BY_REDIS)
def test_a_rule_redis_accepts_is_accepted(acl_rule: str, rules: RedisRulesSettings) -> None:
    check(rules=rules, acl_rule=acl_rule)


@pytest.mark.parametrize(argnames="acl_rule", argvalues=REFUSED_BY_REDIS)
def test_a_rule_redis_refuses_for_its_syntax_is_refused(acl_rule: str, rules: RedisRulesSettings) -> None:
    with pytest.raises(expected_exception=InvalidRequestValueError):
        check(rules=rules, acl_rule=acl_rule)


@pytest.mark.parametrize(argnames="acl_rule", argvalues=REFUSED_AS_PASSWORD_SETTINGS)
def test_a_rule_that_sets_the_password_is_refused_because_the_password_field_owns_it(
    acl_rule: str, rules: RedisRulesSettings
) -> None:
    with pytest.raises(expected_exception=InvalidRequestValueError):
        check(rules=rules, acl_rule=acl_rule)


def test_a_password_shorter_than_redis_allows_is_refused(rules: RedisRulesSettings) -> None:
    with pytest.raises(expected_exception=InvalidRequestValueError):
        check(rules=rules, password="1234567")


def test_a_creation_password_longer_than_the_relay_lets_through_is_refused(rules: RedisRulesSettings) -> None:
    with pytest.raises(expected_exception=InvalidRequestValueError):
        check(rules=rules, password="x" * (rules.password_max_length + 1))


def test_the_acl_rule_pattern_is_built_from_the_configured_words() -> None:
    only_get: RedisRulesSettings = RedisRulesSettings.load().model_copy(
        update={"acl_selector_words": ("[+]get",), "acl_user_flags": ("on",)}
    )

    with pytest.raises(expected_exception=InvalidRequestValueError):
        check(rules=only_get, acl_rule="+set")


@pytest.mark.parametrize(
    argnames=("compression", "allowed"), argvalues=[(0, True), (6, True), (7, False), (-1, False)]
)
def test_a_crdb_compression_outside_the_redis_rules_is_refused(
    compression: int, allowed: bool, rules: RedisRulesSettings
) -> None:
    def check_crdb() -> None:
        ensure_valid_crdb(crdb=CrdbSpec(compression=compression), rules=rules)

    if allowed:
        check_crdb()
    else:
        with pytest.raises(expected_exception=InvalidRequestValueError):
            check_crdb()


def test_a_shards_count_above_the_redis_rules_is_refused(rules: RedisRulesSettings) -> None:
    with pytest.raises(expected_exception=InvalidRequestValueError):
        ensure_valid_database(
            database=NewDatabase(name="orders", memory_size=1, shards_count=rules.shards_count_max + 1),
            rules=rules,
        )


def test_an_update_password_longer_than_the_relay_lets_through_is_refused(rules: RedisRulesSettings) -> None:
    with pytest.raises(expected_exception=InvalidRequestValueError):
        ensure_valid_desired_users(
            users=[
                DesiredUser(name="app", acl_rule="+@all ~*", password="x" * (rules.password_max_length + 1))
            ],
            rules=rules,
        )
