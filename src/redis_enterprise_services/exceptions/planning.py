from typing import ClassVar

from redis_enterprise_services.contract.error_codes import ErrorCode
from redis_enterprise_services.enums.errors import PublicErrorCode
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError


class NoMatchingClusterError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "no_matching_cluster"
    public_code: ClassVar[ErrorCode] = PublicErrorCode.NO_MATCHING_CLUSTER


class MixedNetworksError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "mixed_networks"
    public_code: ClassVar[ErrorCode] = PublicErrorCode.MIXED_NETWORKS


class DuplicateSitesError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "duplicate_sites"
    public_code: ClassVar[ErrorCode] = PublicErrorCode.DUPLICATE_SITES


class InvalidNameError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "invalid_name"
    public_code: ClassVar[ErrorCode] = PublicErrorCode.INVALID_NAME


class NameTakenError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "name_taken"
    public_code: ClassVar[ErrorCode] = PublicErrorCode.NAME_TAKEN
