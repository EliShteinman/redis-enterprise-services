import pytest
from pydantic import ValidationError

from redis_enterprise_services.config.service.auth_settings import AuthSettings


def test_credentials_that_http_basic_can_carry_are_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(name="RES_AUTH__PASSWORD", value="with:colon and space")

    assert AuthSettings.load().password.get_secret_value() == "with:colon and space"


@pytest.mark.parametrize(
    argnames=("variable", "value"),
    argvalues=[
        pytest.param("RES_AUTH__PASSWORD", "סיסמה", id="password-not-ascii"),
        pytest.param("RES_AUTH__PASSWORD", "password\n", id="password-with-newline"),
        pytest.param("RES_AUTH__USERNAME", "ada:pter", id="username-with-separator"),
    ],
)
def test_credentials_that_http_basic_cannot_carry_stop_the_service(
    monkeypatch: pytest.MonkeyPatch, variable: str, value: str
) -> None:
    monkeypatch.setenv(name=variable, value=value)
    with pytest.raises(expected_exception=ValidationError):
        AuthSettings.load()
