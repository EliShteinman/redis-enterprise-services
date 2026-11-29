import os
import shutil
import tempfile
from pathlib import Path

import pytest

from redis_enterprise_services.config.config_files import CONFIG_DIR_VARIABLE, CONFIG_FILE_NAMES
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.config.service.state_settings import StateSettings
from redis_enterprise_services.state.redis_keys import RedisKeys

SHIPPED_CONFIG_DIR: Path = Path(__file__).parent.parent / "helm" / "files"
COMMITTED_SOURCE_BY_CONFIG_FILE: dict[str, str] = {"clusters.yaml": "clusters.example.yaml"}
RELAY_URL_VARIABLE: str = "RES_EDGE__URL"
TEST_RELAY_URL: str = "https://relay.example.com/"


def pytest_configure(config: pytest.Config) -> None:
    directory: Path = Path(tempfile.mkdtemp(prefix="res-config-"))
    for name in CONFIG_FILE_NAMES:
        shutil.copy(SHIPPED_CONFIG_DIR / COMMITTED_SOURCE_BY_CONFIG_FILE.get(name, name), directory / name)
    os.environ[CONFIG_DIR_VARIABLE] = str(directory)
    os.environ[RELAY_URL_VARIABLE] = TEST_RELAY_URL


@pytest.fixture(scope="session")
def config_dir() -> Path:
    return Path(os.environ[CONFIG_DIR_VARIABLE])


@pytest.fixture(scope="session")
def error_settings() -> ErrorSettings:
    return ErrorSettings.load()


@pytest.fixture
def state_keys() -> RedisKeys:
    return RedisKeys(key_prefix="res:", templates=StateSettings.load().keys)
