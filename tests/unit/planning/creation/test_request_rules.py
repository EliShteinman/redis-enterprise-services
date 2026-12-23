import pytest

from redis_enterprise_services.config.defaults.request_limits_settings import RequestLimitsSettings
from redis_enterprise_services.consts.redis_rules import PASSWORD_MAX_LENGTH
from redis_enterprise_services.exceptions.planning import InvalidRequestValueError
from redis_enterprise_services.planning.creation.request_rules import (
    ensure_valid_desired_users,
    ensure_valid_users,
)
from redis_enterprise_services.planning.spec.database_spec import DatabaseUserSpec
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


ACL_RULE_MAX_LENGTH: int = 30
EVERY_REDIS_SYMBOL: RequestLimitsSettings = RequestLimitsSettings(
    acl_rule_max_length=ACL_RULE_MAX_LENGTH, acl_rule_symbols=" \t+-@~%&*.:_{}|()[]>"
)
VALID_PASSWORD: str = "S3cure-Passw0rd"


def check(*, acl_rule: str = "+@all ~*", password: str = VALID_PASSWORD) -> None:
    ensure_valid_users(
        users=[DatabaseUserSpec(name="app", password=password, acl_rule=acl_rule)],
        limits=EVERY_REDIS_SYMBOL,
    )


@pytest.mark.parametrize(argnames="acl_rule", argvalues=ACCEPTED_BY_REDIS)
def test_a_rule_redis_accepts_is_accepted(acl_rule: str) -> None:
    check(acl_rule=acl_rule)


@pytest.mark.parametrize(argnames="acl_rule", argvalues=REFUSED_BY_REDIS)
def test_a_rule_redis_refuses_for_its_syntax_is_refused(acl_rule: str) -> None:
    with pytest.raises(expected_exception=InvalidRequestValueError):
        check(acl_rule=acl_rule)


@pytest.mark.parametrize(argnames="acl_rule", argvalues=REFUSED_AS_PASSWORD_SETTINGS)
def test_a_rule_that_sets_the_password_is_refused_because_the_password_field_owns_it(acl_rule: str) -> None:
    with pytest.raises(expected_exception=InvalidRequestValueError):
        check(acl_rule=acl_rule)


def test_a_password_shorter_than_redis_allows_is_refused() -> None:
    with pytest.raises(expected_exception=InvalidRequestValueError):
        check(password="1234567")


def test_a_creation_password_longer_than_the_cluster_client_lets_through_is_refused() -> None:
    with pytest.raises(expected_exception=InvalidRequestValueError):
        check(password="x" * (PASSWORD_MAX_LENGTH + 1))


def test_an_update_password_longer_than_the_cluster_client_lets_through_is_refused() -> None:
    with pytest.raises(expected_exception=InvalidRequestValueError):
        ensure_valid_desired_users(
            users=[DesiredUser(name="app", acl_rule="+@all ~*", password="x" * (PASSWORD_MAX_LENGTH + 1))],
            limits=EVERY_REDIS_SYMBOL,
        )


def test_a_rule_as_long_as_the_configured_limit_is_accepted() -> None:
    check(acl_rule="~" + "x" * (ACL_RULE_MAX_LENGTH - 1))


def test_a_rule_longer_than_the_configured_limit_is_refused() -> None:
    with pytest.raises(expected_exception=InvalidRequestValueError, match="longer than 30 characters"):
        check(acl_rule="~" + "x" * ACL_RULE_MAX_LENGTH)


@pytest.mark.parametrize(
    argnames="acl_rule", argvalues=["+config|get ~*", "+@all (+set ~b*)", "~a[bc]*", "~a/b"]
)
def test_a_rule_with_a_symbol_that_is_not_configured_is_refused(acl_rule: str) -> None:
    user: DesiredUser = DesiredUser(name="app", acl_rule=acl_rule)
    with pytest.raises(expected_exception=InvalidRequestValueError, match="not allowed"):
        ensure_valid_desired_users(users=[user], limits=RequestLimitsSettings())
