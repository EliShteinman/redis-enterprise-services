from typing import Protocol

from fastapi.requests import HTTPConnection


class CredentialsScheme[Credentials](Protocol):
    async def __call__(self, request: HTTPConnection) -> Credentials | None: ...


class RequestAuthenticator[Credentials](Protocol):
    @property
    def scheme(self) -> CredentialsScheme[Credentials]: ...

    def authenticate(self, *, credentials: Credentials | None) -> None: ...
