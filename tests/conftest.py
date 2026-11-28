import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from redis_enterprise_services.config.config_files import CONFIG_FILE_NAMES
from redis_enterprise_services.config.error_settings import ErrorSettings
from redis_enterprise_services.config.service_config import ServiceConfig, load_service_config
from redis_enterprise_services.state.redis_keys import RedisKeys

CONFIG_DIR: Path = Path(__file__).parent.parent / "helm" / "files"
COMMITTED_SOURCE_BY_CONFIG_FILE: dict[str, str] = {"clusters.yaml": "clusters.example.yaml"}


@pytest.fixture(scope="session")
def config_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    directory: Path = tmp_path_factory.mktemp("config")
    for name in CONFIG_FILE_NAMES:
        shutil.copy(CONFIG_DIR / COMMITTED_SOURCE_BY_CONFIG_FILE.get(name, name), directory / name)
    return directory


@pytest.fixture(scope="session", autouse=True)
def relay_url() -> Iterator[None]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(name="RES_EDGE__URL", value="https://relay.example.com/")
        yield


@pytest.fixture(scope="session")
def service_config(config_dir: Path) -> ServiceConfig:
    return load_service_config(config_dir=config_dir)


@pytest.fixture(scope="session")
def error_settings(service_config: ServiceConfig) -> ErrorSettings:
    return service_config.errors


@pytest.fixture(scope="session")
def state_keys(service_config: ServiceConfig) -> RedisKeys:
    return RedisKeys(key_prefix="res:", templates=service_config.state.keys)
