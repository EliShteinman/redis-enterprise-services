from datetime import timedelta

import pytest
from pydantic import ValidationError

from redis_enterprise_services.config.redis_api.redis_api_settings import CrdbTaskSettings

WAIT: dict[str, object] = {"poll_interval": "2s", "timeout": "600s"}


def test_a_task_result_kept_no_longer_than_the_wait_is_refused() -> None:
    with pytest.raises(expected_exception=ValidationError):
        CrdbTaskSettings.model_validate({"result_ttl": "600s", "wait": WAIT})


def test_a_task_result_kept_longer_than_the_wait_is_accepted() -> None:
    assert CrdbTaskSettings.model_validate({"result_ttl": "601s", "wait": WAIT}).result_ttl == timedelta(
        seconds=601
    )
