from typing import Protocol

from fastapi.security.base import SecurityBase


class RequestAuthenticator[Credentials](Protocol):
    @property
    def scheme(self) -> SecurityBase: ...

    def authenticate(self, *, credentials: Credentials | None) -> None: ...
