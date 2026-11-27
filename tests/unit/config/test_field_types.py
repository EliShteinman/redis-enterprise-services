from datetime import timedelta

import pytest
from pydantic import TypeAdapter

from redis_enterprise_services.config.field_types import Duration


@pytest.mark.parametrize(
    argnames=("written", "expected"),
    argvalues=[
        ("500ms", timedelta(milliseconds=500)),
        ("30s", timedelta(seconds=30)),
        ("2m", timedelta(minutes=2)),
        ("1h", timedelta(hours=1)),
        ("7d", timedelta(days=7)),
        (1.5, timedelta(seconds=1.5)),
    ],
)
def test_a_duration_is_read_with_its_unit_or_as_seconds(written: str | float, expected: timedelta) -> None:
    assert TypeAdapter(Duration).validate_python(written) == expected
