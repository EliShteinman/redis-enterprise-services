from typing import ClassVar

from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError


class UnauthenticatedError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "unauthenticated"

    def __init__(self, *, message: str, challenge: str) -> None:
        super().__init__(message=message)
        self.challenge: str = challenge
