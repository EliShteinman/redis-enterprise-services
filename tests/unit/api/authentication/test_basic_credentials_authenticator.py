import secrets

import pytest
from fastapi.security import HTTPBasicCredentials
from pydantic import SecretStr

from redis_enterprise_services.api.authentication.basic_credentials_authenticator import (
    BasicCredentialsAuthenticator,
)
from redis_enterprise_services.exceptions.authentication import UnauthenticatedError

USERNAME: str = "adapter"
PASSWORD: str = secrets.token_urlsafe(16)


@pytest.fixture
def authenticator() -> BasicCredentialsAuthenticator:
    return BasicCredentialsAuthenticator(username=SecretStr(USERNAME), password=SecretStr(PASSWORD))


def test_the_configured_credentials_are_accepted(authenticator: BasicCredentialsAuthenticator) -> None:
    authenticator.authenticate(credentials=HTTPBasicCredentials(username=USERNAME, password=PASSWORD))


@pytest.mark.parametrize(
    argnames="credentials",
    argvalues=[
        pytest.param(HTTPBasicCredentials(username="other", password=PASSWORD), id="wrong-username"),
        pytest.param(HTTPBasicCredentials(username=USERNAME, password="other"), id="wrong-password"),
        pytest.param(None, id="missing"),
    ],
)
def test_other_or_missing_credentials_are_refused(
    authenticator: BasicCredentialsAuthenticator, credentials: HTTPBasicCredentials | None
) -> None:
    with pytest.raises(expected_exception=UnauthenticatedError):
        authenticator.authenticate(credentials=credentials)
