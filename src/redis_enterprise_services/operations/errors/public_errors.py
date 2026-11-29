from redis_enterprise_services.config.service.error_settings import ErrorCodeRule, ErrorSettings
from redis_enterprise_services.enums.errors import PublicErrorCode, operation_error_code
from redis_enterprise_services.exceptions.base import ErrorResource, RedisEnterpriseServicesError
from redis_enterprise_services.operations.errors.public_error import PublicError


def public_error(
    *,
    errors: ErrorSettings,
    code: PublicErrorCode,
    message: str,
    cluster_url: str | None = None,
    cluster_error_code: str | None = None,
    resources: list[ErrorResource] | None = None,
) -> PublicError:
    rule: ErrorCodeRule = errors.rule_of(code=code)
    if not rule.shows_cluster_details:
        return PublicError(code=code, kind=rule.kind, message=message, resources=resources)
    return PublicError(
        code=code,
        kind=rule.kind,
        message=message,
        cluster_url=cluster_url,
        cluster_error_code=cluster_error_code,
        resources=resources,
    )


def public_error_of(
    *, errors: ErrorSettings, error: RedisEnterpriseServicesError, fallback_cluster_url: str | None = None
) -> PublicError:
    return public_error(
        errors=errors,
        code=operation_error_code(errors.public_code_of(internal_code=error.code)),
        message=error.message,
        cluster_url=(error.cluster.url if error.cluster else None) or fallback_cluster_url,
        cluster_error_code=error.cluster.error_code if error.cluster else None,
        resources=error.resources,
    )


def rejection_error_of(
    *, errors: ErrorSettings, error: RedisEnterpriseServicesError, fallback_cluster_url: str | None = None
) -> PublicError:
    published: PublicError = public_error_of(
        errors=errors, error=error, fallback_cluster_url=fallback_cluster_url
    )
    return internal_error(errors=errors) if published.code is PublicErrorCode.INTERNAL_ERROR else published


def internal_error(*, errors: ErrorSettings) -> PublicError:
    return public_error(errors=errors, code=PublicErrorCode.INTERNAL_ERROR, message=errors.messages.internal)


def unexpected_error(*, errors: ErrorSettings, error: BaseException) -> PublicError:
    return public_error(
        errors=errors,
        code=PublicErrorCode.INTERNAL_ERROR,
        message=errors.messages.unexpected.format(error_type=type(error).__name__),
    )
