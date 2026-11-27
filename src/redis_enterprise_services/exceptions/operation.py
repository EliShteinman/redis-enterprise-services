from typing import ClassVar

from redis_enterprise_services.contract.error_codes import ErrorCode
from redis_enterprise_services.enums.errors import ApiErrorCode
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError


class OperationNotFoundError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "operation_not_found"
    public_code: ClassVar[ErrorCode] = ApiErrorCode.OPERATION_NOT_FOUND


class UnreadableOperationRecordError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "unreadable_operation_record"


class NoActiveTraceError(RedisEnterpriseServicesError):
    code: ClassVar[str] = "no_active_trace"
