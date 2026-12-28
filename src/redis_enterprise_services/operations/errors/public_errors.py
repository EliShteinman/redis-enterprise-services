from redis_enterprise_services.consts.errors import (
    ERROR_CODE_RULES,
    INTERNAL_ERROR_MESSAGE,
    UNEXPECTED_ERROR_MESSAGE,
)
from redis_enterprise_services.enums.errors import (
    PublicErrorCode,
    operation_error_code,
)
from redis_enterprise_services.exceptions.base import (
    DivergedField,
    ErrorField,
    ErrorResource,
    RedisEnterpriseServicesError,
)
from redis_enterprise_services.models.error_code_rule import ErrorCodeRule
from redis_enterprise_services.operations.errors.public_codes import public_code_of
from redis_enterprise_services.operations.errors.public_error import PublicError


def public_error(
    *,
    code: PublicErrorCode,
    message: str,
    cluster_url: str | None = None,
    cluster_error_code: str | None = None,
    resources: list[ErrorResource] | None = None,
    fields: list[ErrorField] | None = None,
    diverged_fields: list[DivergedField] | None = None,
) -> PublicError:
    rule: ErrorCodeRule = ERROR_CODE_RULES[code]
    return PublicError(
        code=code,
        kind=rule.kind,
        message=message,
        cluster_url=cluster_url if rule.shows_cluster_details else None,
        cluster_error_code=cluster_error_code if rule.shows_cluster_details else None,
        resources=resources,
        fields=fields,
        diverged_fields=diverged_fields,
    )


def public_error_of(
    *, error: RedisEnterpriseServicesError, fallback_cluster_url: str | None = None
) -> PublicError:
    return public_error(
        code=operation_error_code(public_code_of(internal_code=error.code)),
        message=error.message,
        cluster_url=reported_cluster_url(error=error, fallback_cluster_url=fallback_cluster_url),
        cluster_error_code=error.cluster.error_code if error.cluster else None,
        resources=error.resources,
        fields=error.fields,
        diverged_fields=error.diverged_fields,
    )


def reported_cluster_url(
    *, error: RedisEnterpriseServicesError, fallback_cluster_url: str | None
) -> str | None:
    if error.cluster and error.cluster.url:
        return error.cluster.url
    return fallback_cluster_url


def rejection_error_of(
    *, error: RedisEnterpriseServicesError, fallback_cluster_url: str | None = None
) -> PublicError:
    published: PublicError = public_error_of(error=error, fallback_cluster_url=fallback_cluster_url)
    return internal_error() if published.code is PublicErrorCode.INTERNAL_ERROR else published


def internal_error() -> PublicError:
    return public_error(code=PublicErrorCode.INTERNAL_ERROR, message=INTERNAL_ERROR_MESSAGE)


def unexpected_error(*, error: BaseException) -> PublicError:
    return public_error(
        code=PublicErrorCode.INTERNAL_ERROR,
        message=UNEXPECTED_ERROR_MESSAGE.format(error_type=type(error).__name__),
    )
