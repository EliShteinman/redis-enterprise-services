import pytest

from redis_enterprise_services.config.defaults.request_limits_settings import RequestLimitsSettings
from redis_enterprise_services.exceptions.planning import InvalidRequestValueError
from redis_enterprise_services.planning.update.default_user_password_rules import DefaultUserPasswordRules

RULES: DefaultUserPasswordRules = DefaultUserPasswordRules(
    limits=RequestLimitsSettings(default_user_password_max_length=12)
)


@pytest.mark.parametrize(argnames="password", argvalues=["", "x" * 7, "x" * 13])
def test_a_password_outside_the_limits_is_refused(password: str) -> None:
    with pytest.raises(expected_exception=InvalidRequestValueError):
        RULES.ensure_valid(password=password)


@pytest.mark.parametrize(argnames="password", argvalues=["x" * 8, "x" * 12])
def test_a_password_at_the_limits_is_accepted(password: str) -> None:
    RULES.ensure_valid(password=password)
