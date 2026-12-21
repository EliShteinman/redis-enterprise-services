from typing import ClassVar

from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError


class OpenApiContractMismatchError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "openapi_contract_mismatch"
