import asyncio
import base64
import secrets

import pytest
from fastapi.requests import HTTPConnection
from pydantic import SecretStr
from starlette.authentication import AuthenticationError

from redis_enterprise_services.api.authentication.basic_authentication_backend import (
    BasicAuthenticationBackend,
)

USERNAME: str = "adapter"
PASSWORD: str = secrets.token_urlsafe(16)
OPEN_PATH: str = "/health"


def basic(*, username: str, password: str) -> str:
    return f"Basic {base64.b64encode(f'{username}:{password}'.encode()).decode()}"


def authenticate(*, path: str = "/v1/any", authorization: str | None) -> bool:
    backend: BasicAuthenticationBackend = BasicAuthenticationBackend(
        username=SecretStr(USERNAME), password=SecretStr(PASSWORD), open_paths=frozenset({OPEN_PATH})
    )
    headers: list[tuple[bytes, bytes]] = [(b"authorization", authorization.encode())] if authorization else []
    connection: HTTPConnection = HTTPConnection(scope={"type": "http", "path": path, "headers": headers})
    return bool(asyncio.run(backend.authenticate(connection)))


def test_the_configured_credentials_are_accepted() -> None:
    assert authenticate(authorization=basic(username=USERNAME, password=PASSWORD))


@pytest.mark.parametrize(
    argnames="authorization",
    argvalues=[
        pytest.param(basic(username="other", password=PASSWORD), id="wrong-username"),
        pytest.param(basic(username=USERNAME, password="other"), id="wrong-password"),
        pytest.param("Basic !!!", id="unreadable"),
        pytest.param("Bearer token", id="another-scheme"),
        pytest.param(None, id="missing"),
    ],
)
def test_other_or_missing_credentials_are_refused(authorization: str | None) -> None:
    with pytest.raises(expected_exception=AuthenticationError):
        authenticate(authorization=authorization)


def test_an_open_path_needs_no_credentials() -> None:
    assert not authenticate(path=OPEN_PATH, authorization=None)


@pytest.mark.parametrize(argnames="path", argvalues=["/health/", "/health/x", "/v1/health", "/unknown"])
def test_only_the_exact_open_path_is_open(path: str) -> None:
    with pytest.raises(expected_exception=AuthenticationError):
        authenticate(path=path, authorization=None)
