import os
import shutil
import tempfile
from pathlib import Path

import pytest

from redis_enterprise_services.config.config_files import CONFIG_DIR_VARIABLE, CONFIG_FILE_NAMES
from redis_enterprise_services.state.redis_keys import RedisKeys

SHIPPED_CONFIG_DIR: Path = Path(__file__).parent.parent / "helm" / "files"
COMMITTED_SOURCE_BY_CONFIG_FILE: dict[str, str] = {"clusters.yaml": "clusters.example.yaml"}
CLUSTER_CLIENT_URL_VARIABLE: str = "RES_CLUSTER_CLIENT__URL"
TEST_CLUSTER_CLIENT_URL: str = "https://cluster-client.example.com/"


def pytest_configure(config: pytest.Config) -> None:
    directory: Path = Path(tempfile.mkdtemp(prefix="res-config-"))
    for name in CONFIG_FILE_NAMES:
        shutil.copy(SHIPPED_CONFIG_DIR / COMMITTED_SOURCE_BY_CONFIG_FILE.get(name, name), directory / name)
    os.environ[CONFIG_DIR_VARIABLE] = str(directory)
    os.environ[CLUSTER_CLIENT_URL_VARIABLE] = TEST_CLUSTER_CLIENT_URL


@pytest.fixture(scope="session")
def config_dir() -> Path:
    return Path(os.environ[CONFIG_DIR_VARIABLE])


@pytest.fixture
def state_keys() -> RedisKeys:
    return RedisKeys(key_prefix="res:")
