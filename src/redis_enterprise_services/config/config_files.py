import os
from pathlib import Path

import yaml
from pydantic import JsonValue

CONFIG_FILE_NAMES: tuple[str, ...] = ("clusters.yaml", "defaults.yaml", "service.yaml", "redis_api.yaml")
CONFIG_DIR_VARIABLE: str = "RES_CONFIG_DIR"

type ConfigSections = dict[str, JsonValue]


def config_dir_from_environment() -> Path:
    config_dir: str | None = os.environ.get(CONFIG_DIR_VARIABLE)
    if not config_dir:
        raise ValueError(f"{CONFIG_DIR_VARIABLE} is not set: it names the folder of the config files")
    return Path(config_dir)


def read_config_files() -> ConfigSections:
    sections: ConfigSections = {}
    for name in CONFIG_FILE_NAMES:
        path: Path = config_dir_from_environment() / name
        if path.is_file():
            sections.update(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
    return sections


def config_section(*, section: str) -> dict[str, JsonValue]:
    values: JsonValue = read_config_files().get(section) or {}
    if not isinstance(values, dict):
        raise ValueError(f"config section {section} is not a mapping")
    return values


def reject_unknown_sections(*, known: set[str]) -> None:
    unknown: set[str] = set(read_config_files()) - known
    if unknown:
        raise ValueError(f"unknown config sections: {sorted(unknown)}, expected only {sorted(known)}")
