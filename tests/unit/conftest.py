import os

import pytest

from redis_enterprise_services.config.service_config import ServiceConfig
from redis_enterprise_services.config.topic_settings import TopicSettings


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    for field in ServiceConfig.model_fields.values():
        if isinstance(field.annotation, type) and issubclass(field.annotation, TopicSettings):
            monkeypatch.setitem(field.annotation.model_config, "env_file", None)
    for name in [name for name in os.environ if name.upper().startswith("RES_")]:
        monkeypatch.delenv(name=name)
    monkeypatch.setenv(name="RES_STATE__URL", value="redis://unused:unused@unused-in-unit-tests:6379")
    monkeypatch.setenv(name="RES_STATE__KEY_PREFIX", value="unused-in-unit-tests:")
    monkeypatch.setenv(name="RES_EDGE__URL", value="https://relay.example.com/")
