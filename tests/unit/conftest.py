import os

import pytest

from redis_enterprise_services.config.config_files import CONFIG_DIR_VARIABLE
from redis_enterprise_services.config.topic_settings import TopicSettings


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
