import base64
import os
import secrets

import pytest

from redis_enterprise_services.config.config_files import CONFIG_DIR_VARIABLE
from redis_enterprise_services.config.topic_settings import TopicSettings

TEST_CALLER_USERNAME: str = "test-adapter"
TEST_CALLER_PASSWORD: str = secrets.token_urlsafe(16)


def every_topic(*, base: type[TopicSettings] = TopicSettings) -> list[type[TopicSettings]]:
    return [topic for subclass in base.__subclasses__() for topic in [subclass, *every_topic(base=subclass)]]


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    for topic in every_topic():
        monkeypatch.setitem(topic.model_config, "env_file", None)
    config_dir: str = os.environ[CONFIG_DIR_VARIABLE]
    for name in [name for name in os.environ if name.upper().startswith("RES_")]:
        monkeypatch.delenv(name=name)
    monkeypatch.setenv(name=CONFIG_DIR_VARIABLE, value=config_dir)
    monkeypatch.setenv(name="RES_STATE__URL", value="redis://unused:unused@unused-in-unit-tests:6379")
    monkeypatch.setenv(name="RES_STATE__KEY_PREFIX", value="unused-in-unit-tests:")
    monkeypatch.setenv(name="RES_CLUSTER_CLIENT__URL", value="https://cluster-client.example.com/")
    monkeypatch.setenv(name="RES_AUTH__USERNAME", value=TEST_CALLER_USERNAME)
    monkeypatch.setenv(name="RES_AUTH__PASSWORD", value=TEST_CALLER_PASSWORD)


@pytest.fixture
def caller_credentials() -> dict[str, str]:
    encoded: str = base64.b64encode(f"{TEST_CALLER_USERNAME}:{TEST_CALLER_PASSWORD}".encode()).decode()
    return {"Authorization": f"Basic {encoded}"}
