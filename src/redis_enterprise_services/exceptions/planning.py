from typing import ClassVar

from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError


class NoMatchingClusterError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "no_matching_cluster"


class InvalidNameError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "invalid_name"


class NameTakenError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "name_taken"


class InvalidRequestValueError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "invalid_request_value"
