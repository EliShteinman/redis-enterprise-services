import pytest

from redis_enterprise_services.config.defaults.database_defaults_settings import DatabaseDefaultsSettings
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.planning.spec.database_defaults_validation import (
    reject_configured_shards_above_limit,
)


@pytest.fixture
def configured_shards() -> int:
    return DatabaseDefaultsSettings.load().single_site.sharding_values.shards_count or 0


def test_a_configured_shards_count_at_the_limit_is_accepted(configured_shards: int) -> None:
    reject_configured_shards_above_limit(
        settings=DatabaseDefaultsSettings.load(), clusters=[], limit=configured_shards
    )


def test_a_configured_shards_count_above_the_limit_stops_the_service(configured_shards: int) -> None:
    with pytest.raises(expected_exception=ConfigurationError, match="shards_count_max"):
        reject_configured_shards_above_limit(
            settings=DatabaseDefaultsSettings.load(), clusters=[], limit=configured_shards - 1
        )
