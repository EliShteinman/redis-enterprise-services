from redis_enterprise_services.config.defaults.request_limits_settings import RequestLimitsSettings
from redis_enterprise_services.exceptions.planning import InvalidRequestValueError


class DatabaseSizeLimits:
    def __init__(self, *, limits: RequestLimitsSettings) -> None:
        self._limits: RequestLimitsSettings = limits

    def ensure_within(self, *, memory_size: int | None, shards_count: int | None) -> None:
        problems: list[str] = [
            *above_limit_problems(field="memory_size", value=memory_size, limit=self._limits.memory_size_max),
            *above_limit_problems(
                field="shards_count", value=shards_count, limit=self._limits.shards_count_max
            ),
        ]
        if problems:
            raise InvalidRequestValueError(message="; ".join(problems))


def above_limit_problems(*, field: str, value: int | None, limit: int) -> list[str]:
    if value and value > limit:
        return [f"{field} {value} is above the configured limit, {limit}"]
    return []
