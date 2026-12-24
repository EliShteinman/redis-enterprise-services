import pytest
from pydantic import ValidationError

from redis_enterprise_services.config.service.api_settings import ApiSettings


def test_a_public_url_that_cannot_be_sent_in_a_header_stops_the_start() -> None:
    with pytest.raises(expected_exception=ValidationError):
        ApiSettings(public_url="https://שער.example")
