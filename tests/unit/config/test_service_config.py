import shutil
from pathlib import Path

import pytest

from redis_enterprise_services.config.service_config import load_service_config

ADMIN_LOGIN_LINE: str = "    password: FILL-IN-CLUSTER-ADMIN-PASSWORD\n"
NAME_TAKEN_RULE: str = (
    "    name_taken:\n      kind: customer_fixable\n      http_status: 500\n"
    "      meaning: a name is taken on the cluster\n"
)


@pytest.fixture
def editable_config_dir(config_dir: Path, tmp_path: Path) -> Path:
    directory: Path = tmp_path / "config"
    shutil.copytree(src=config_dir, dst=directory)
    return directory


def test_the_shipped_config_files_load(config_dir: Path) -> None:
    assert load_service_config(config_dir=config_dir).clusters


def test_without_the_service_files_every_value_comes_from_the_model_defaults(
    config_dir: Path, tmp_path: Path
) -> None:
    clusters_only: Path = tmp_path / "clusters-only"
    clusters_only.mkdir()
    shutil.copy(config_dir / "clusters.yaml", clusters_only / "clusters.yaml")

    assert load_service_config(config_dir=clusters_only) == load_service_config(config_dir=config_dir)


def test_a_cluster_that_cannot_be_configured_is_refused_when_the_config_loads(
    editable_config_dir: Path,
) -> None:
    clusters_file: Path = editable_config_dir / "clusters.yaml"
    clusters_file.write_text(
        data=clusters_file.read_text(encoding="utf-8").replace(ADMIN_LOGIN_LINE, ""), encoding="utf-8"
    )

    with pytest.raises(expected_exception=ValueError, match="has no password"):
        load_service_config(config_dir=editable_config_dir)


def test_a_misspelled_section_is_refused_when_the_config_loads(editable_config_dir: Path) -> None:
    service_file: Path = editable_config_dir / "service.yaml"
    service_file.write_text(
        data=service_file.read_text(encoding="utf-8").replace("\nlog:", "\nlogs:"), encoding="utf-8"
    )

    with pytest.raises(expected_exception=ValueError, match="unknown config sections"):
        load_service_config(config_dir=editable_config_dir)


def test_a_public_error_code_without_a_rule_is_refused_when_the_config_loads(
    editable_config_dir: Path,
) -> None:
    service_file: Path = editable_config_dir / "service.yaml"
    service_file.write_text(
        data=service_file.read_text(encoding="utf-8").replace(NAME_TAKEN_RULE, ""),
        encoding="utf-8",
    )

    with pytest.raises(expected_exception=ValueError, match="errors has no entry for"):
        load_service_config(config_dir=editable_config_dir)


def test_a_crdb_compression_outside_the_redis_rules_is_refused_when_the_config_loads(
    editable_config_dir: Path,
) -> None:
    defaults_file: Path = editable_config_dir / "defaults.yaml"
    defaults_file.write_text(
        data=defaults_file.read_text(encoding="utf-8").replace("compression: 3", "compression: 7"),
        encoding="utf-8",
    )

    with pytest.raises(expected_exception=ValueError, match="outside redis_rules"):
        load_service_config(config_dir=editable_config_dir)


def test_a_database_list_without_the_fields_the_delete_check_reads_is_refused_when_the_config_loads(
    editable_config_dir: Path,
) -> None:
    api_file: Path = editable_config_dir / "redis_api.yaml"
    api_file.write_text(
        data=api_file.read_text(encoding="utf-8").replace(
            "    - roles_permissions\n  active_status", "  active_status"
        ),
        encoding="utf-8",
    )

    with pytest.raises(expected_exception=ValueError, match=r"database\.list_fields lacks"):
        load_service_config(config_dir=editable_config_dir)
