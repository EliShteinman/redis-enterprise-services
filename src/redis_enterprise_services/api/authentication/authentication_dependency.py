from typing import Annotated

from fastapi import Depends, Security, params

from redis_enterprise_services.api.authentication.request_authenticator import RequestAuthenticator


def authentication_dependency[Credentials](
    *, authenticator: RequestAuthenticator[Credentials]
) -> params.Depends:
    def authenticate_request(
        credentials: Annotated[Credentials | None, Security(dependency=authenticator.scheme)],
    ) -> None:
        authenticator.authenticate(credentials=credentials)

    return Depends(dependency=authenticate_request)
