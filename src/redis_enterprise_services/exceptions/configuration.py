from typing import ClassVar

from redis_enterprise_services.contract.error_codes import ErrorCode
from redis_enterprise_services.enums.errors import PublicErrorCode
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError


class ConfigurationError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "configuration_error"
    public_code: ClassVar[ErrorCode] = PublicErrorCode.CONFIGURATION_ERROR
