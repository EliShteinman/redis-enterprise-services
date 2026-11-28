from datetime import timedelta

import pytest
from pydantic import ValidationError

from redis_enterprise_services.config.redis_api_settings import CrdbTaskSettings
from redis_enterprise_services.config.service_config import ServiceConfig

WAIT: dict[str, object] = {"poll_interval": "2s", "timeout": "600s"}


def task_settings(*, shipped: CrdbTaskSettings, result_ttl: str) -> dict[str, object]:
    return {**shipped.model_dump(exclude={"result_ttl", "wait"}), "result_ttl": result_ttl, "wait": WAIT}


def test_a_task_result_kept_no_longer_than_the_wait_is_refused(service_config: ServiceConfig) -> None:
    with pytest.raises(expected_exception=ValidationError):
        CrdbTaskSettings.model_validate(task_settings(shipped=service_config.crdb.task, result_ttl="600s"))


def test_a_task_result_kept_longer_than_the_wait_is_accepted(service_config: ServiceConfig) -> None:
    assert CrdbTaskSettings.model_validate(
        task_settings(shipped=service_config.crdb.task, result_ttl="601s")
    ).result_ttl == timedelta(seconds=601)
