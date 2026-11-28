import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from redis_enterprise_services.config.config_files import CONFIG_FILE_NAMES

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
