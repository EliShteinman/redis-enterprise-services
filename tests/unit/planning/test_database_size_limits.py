import pytest

from redis_enterprise_services.config.defaults.request_limits_settings import RequestLimitsSettings
from redis_enterprise_services.exceptions.planning import InvalidRequestValueError
from redis_enterprise_services.planning.database_size_limits import DatabaseSizeLimits

LIMITS: DatabaseSizeLimits = DatabaseSizeLimits(
    limits=RequestLimitsSettings(memory_size_max=1000, shards_count_max=4)
)


def test_sizes_at_the_configured_limits_are_accepted() -> None:
    LIMITS.ensure_within(memory_size=1000, shards_count=4)


def test_sizes_that_were_not_sent_are_accepted() -> None:
    LIMITS.ensure_within(memory_size=None, shards_count=None)


@pytest.mark.parametrize(
    argnames=("memory_size", "shards_count", "message"),
    argvalues=[
        pytest.param(1001, None, "memory_size 1001 is above the configured limit, 1000", id="memory"),
        pytest.param(None, 5, "shards_count 5 is above the configured limit, 4", id="shards"),
    ],
)
def test_a_size_above_its_configured_limit_is_refused(
    memory_size: int | None, shards_count: int | None, message: str
) -> None:
    with pytest.raises(expected_exception=InvalidRequestValueError, match=message):
        LIMITS.ensure_within(memory_size=memory_size, shards_count=shards_count)
