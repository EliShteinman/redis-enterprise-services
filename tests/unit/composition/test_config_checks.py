import pytest

from redis_enterprise_services.composition.config_checks import reject_inconsistent_config
from redis_enterprise_services.exceptions.configuration import ConfigurationError


def test_the_shipped_config_is_consistent() -> None:
    reject_inconsistent_config(clusters=[])


def test_a_shards_limit_below_the_configured_shards_stops_the_service(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(name="RES_REQUEST_LIMITS__SHARDS_COUNT_MAX", value="1")

    with pytest.raises(expected_exception=ConfigurationError, match="shards_count_max"):
        reject_inconsistent_config(clusters=[])
