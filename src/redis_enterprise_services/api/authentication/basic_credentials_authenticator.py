from secrets import compare_digest

from fastapi.security import HTTPBasicCredentials
from pydantic import SecretStr

from redis_enterprise_services.api.authentication.readable_basic_scheme import ReadableBasicScheme
from redis_enterprise_services.consts.authentication import BASIC_CHALLENGE, BASIC_REALM, BASIC_SCHEME_NAME
from redis_enterprise_services.exceptions.authentication import UnauthenticatedError


class BasicCredentialsAuthenticator:
    def __init__(self, *, username: SecretStr, password: SecretStr) -> None:
        self._username: SecretStr = username
        self._password: SecretStr = password
        self._scheme: ReadableBasicScheme = ReadableBasicScheme(
            scheme_name=BASIC_SCHEME_NAME, realm=BASIC_REALM, auto_error=False
        )

    @property
    def scheme(self) -> ReadableBasicScheme:
        return self._scheme

    def authenticate(self, *, credentials: HTTPBasicCredentials | None) -> None:
        if not credentials:
            raise UnauthenticatedError(
                message="the request has no readable basic credentials", challenge=BASIC_CHALLENGE
            )
        if not self._match(credentials=credentials):
            raise UnauthenticatedError(message="the credentials are wrong", challenge=BASIC_CHALLENGE)

    def _match(self, *, credentials: HTTPBasicCredentials) -> bool:
        username_matches: bool = equal_in_constant_time(given=credentials.username, expected=self._username)
        password_matches: bool = equal_in_constant_time(given=credentials.password, expected=self._password)
        return username_matches and password_matches


def equal_in_constant_time(*, given: str, expected: SecretStr) -> bool:
    return compare_digest(given.encode(), expected.get_secret_value().encode())
