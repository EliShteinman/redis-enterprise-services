import os
from pathlib import Path

import yaml
from pydantic import JsonValue

CONFIG_FILE_NAMES: tuple[str, ...] = ("clusters.yaml", "defaults.yaml", "service.yaml", "redis_api.yaml")
CONFIG_DIR_VARIABLE: str = "RES_CONFIG_DIR"

type ConfigSections = dict[str, JsonValue]


def read_config_files(*, config_dir: Path) -> ConfigSections:
    sections: ConfigSections = {}
    for name in CONFIG_FILE_NAMES:
        path: Path = config_dir / name
        if path.is_file():
            sections.update(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
    return sections


def reject_unknown_sections(*, sections: ConfigSections, known: set[str]) -> None:
    unknown: set[str] = set(sections) - known
    if unknown:
        raise ValueError(f"unknown config sections: {sorted(unknown)}, expected only {sorted(known)}")


def config_dir_from_environment() -> Path:
    return Path(os.environ[CONFIG_DIR_VARIABLE])
