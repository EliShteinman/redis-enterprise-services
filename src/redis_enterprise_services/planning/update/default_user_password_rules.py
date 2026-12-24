from redis_enterprise_services.config.defaults.request_limits_settings import RequestLimitsSettings
from redis_enterprise_services.consts.redis_rules import PASSWORD_MIN_LENGTH
from redis_enterprise_services.exceptions.planning import InvalidRequestValueError


class DefaultUserPasswordRules:
    def __init__(self, *, limits: RequestLimitsSettings) -> None:
        self._max_length: int = limits.default_user_password_max_length

    def ensure_valid(self, *, password: str) -> None:
        if len(password) < PASSWORD_MIN_LENGTH:
            raise InvalidRequestValueError(
                message=f"password is shorter than {PASSWORD_MIN_LENGTH} characters"
            )
        if len(password) > self._max_length:
            raise InvalidRequestValueError(message=f"password is longer than {self._max_length} characters")
