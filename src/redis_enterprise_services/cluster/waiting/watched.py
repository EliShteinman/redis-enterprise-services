from typing import Protocol

from pydantic import JsonValue

from redis_enterprise_services.config.redis_api.redis_api_settings import WaitSettings
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError


class Watched[TRead](Protocol):
    @property
    def subject(self) -> str: ...

    @property
    def wait(self) -> WaitSettings: ...

    @property
    def done_status(self) -> str: ...

    @property
    def failed_statuses(self) -> frozenset[str]: ...

    def read(self) -> TRead: ...

    def fields_of(self, answer: TRead) -> JsonValue: ...

    def failure_error(self, *, status: str, last_read: TRead) -> RedisEnterpriseServicesError: ...

    def timeout_error(self) -> RedisEnterpriseServicesError: ...
