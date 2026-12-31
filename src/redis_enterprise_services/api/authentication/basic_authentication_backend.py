from secrets import compare_digest

from fastapi.exceptions import HTTPException
from fastapi.requests import HTTPConnection
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import SecretStr
from starlette.authentication import (
    AuthCredentials,
    AuthenticationBackend,
    AuthenticationError,
    BaseUser,
    SimpleUser,
)

BASIC_SCHEME: HTTPBasic = HTTPBasic(auto_error=False)


class BasicAuthenticationBackend(AuthenticationBackend):
    def __init__(self, *, username: SecretStr, password: SecretStr, open_paths: frozenset[str]) -> None:
        self._username: SecretStr = username
        self._password: SecretStr = password
        self._open_paths: frozenset[str] = open_paths

    async def authenticate(self, conn: HTTPConnection) -> tuple[AuthCredentials, BaseUser] | None:
        if conn.scope["path"] in self._open_paths:
            return None
        credentials: HTTPBasicCredentials = await sent_credentials(connection=conn)
        if not self._match(credentials=credentials):
            raise AuthenticationError("the credentials are wrong")
        return AuthCredentials(), SimpleUser(username=credentials.username)

    def _match(self, *, credentials: HTTPBasicCredentials) -> bool:
        username_matches: bool = equal_in_constant_time(given=credentials.username, expected=self._username)
        password_matches: bool = equal_in_constant_time(given=credentials.password, expected=self._password)
        return username_matches and password_matches


async def sent_credentials(*, connection: HTTPConnection) -> HTTPBasicCredentials:
    try:
        credentials: HTTPBasicCredentials | None = await BASIC_SCHEME(connection)
    except HTTPException as error:
        raise AuthenticationError("the basic credentials are not readable") from error
    if not credentials:
        raise AuthenticationError("the request has no basic credentials")
    return credentials


def equal_in_constant_time(*, given: str, expected: SecretStr) -> bool:
    return compare_digest(given.encode(), expected.get_secret_value().encode())
