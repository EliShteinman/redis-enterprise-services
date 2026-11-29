import shutil
from pathlib import Path

import pytest

from redis_enterprise_services.composition.config_checks import CONFIG_TOPICS, reject_inconsistent_config
from redis_enterprise_services.config.clusters.cluster_tree import (
    cluster_tree_from_files,
    configured_clusters,
)
from redis_enterprise_services.config.config_files import CONFIG_DIR_VARIABLE, reject_unknown_sections
from redis_enterprise_services.config.redis_api.redis_api_settings import (
    ClusterApiSettings,
)
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.config.topic_settings import TopicSettings

TOPICS: list[type[TopicSettings]] = list(CONFIG_TOPICS)
KNOWN_SECTIONS: set[str] = {topic.section for topic in TOPICS} | {"clusters"}
ADMIN_LOGIN_LINE: str = "    password: FILL-IN-CLUSTER-ADMIN-PASSWORD\n"
NAME_TAKEN_RULE: str = (
    "    name_taken:\n      kind: customer_fixable\n      http_status: 500\n"
    "      meaning: a name is taken on the cluster\n"
)


@pytest.fixture
def editable_config_dir(config_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory: Path = tmp_path / "config"
    shutil.copytree(src=config_dir, dst=directory)
    monkeypatch.setenv(name=CONFIG_DIR_VARIABLE, value=str(directory))
    return directory


def test_the_shipped_cluster_file_configures_clusters() -> None:
    assert configured_clusters(tree=cluster_tree_from_files(), api_scheme=ClusterApiSettings.load().scheme)


@pytest.mark.parametrize(argnames="topic", argvalues=TOPICS, ids=[topic.section for topic in TOPICS])
def test_without_the_service_files_a_topic_takes_its_model_defaults(
    topic: type[TopicSettings], config_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shipped: TopicSettings = topic.load()
    clusters_only: Path = tmp_path / "clusters-only"
    clusters_only.mkdir()
    shutil.copy(config_dir / "clusters.yaml", clusters_only / "clusters.yaml")
    monkeypatch.setenv(name=CONFIG_DIR_VARIABLE, value=str(clusters_only))

    assert topic.load() == shipped


def test_a_cluster_that_cannot_be_configured_is_refused(editable_config_dir: Path) -> None:
    clusters_file: Path = editable_config_dir / "clusters.yaml"
    clusters_file.write_text(
        data=clusters_file.read_text(encoding="utf-8").replace(ADMIN_LOGIN_LINE, ""), encoding="utf-8"
    )

    with pytest.raises(expected_exception=ValueError, match="has no password"):
        configured_clusters(tree=cluster_tree_from_files(), api_scheme=ClusterApiSettings.load().scheme)


def test_a_misspelled_section_is_refused(editable_config_dir: Path) -> None:
    service_file: Path = editable_config_dir / "service.yaml"
    service_file.write_text(
        data=service_file.read_text(encoding="utf-8").replace("\nlog:", "\nlogs:"), encoding="utf-8"
    )

    with pytest.raises(expected_exception=ValueError, match="unknown config sections"):
        reject_unknown_sections(known=KNOWN_SECTIONS)


def test_a_public_error_code_without_a_rule_is_refused(editable_config_dir: Path) -> None:
    service_file: Path = editable_config_dir / "service.yaml"
    service_file.write_text(
        data=service_file.read_text(encoding="utf-8").replace(NAME_TAKEN_RULE, ""), encoding="utf-8"
    )

    with pytest.raises(expected_exception=ValueError, match="errors has no entry for"):
        ErrorSettings.load()


def test_a_crdb_compression_outside_the_redis_rules_is_refused(editable_config_dir: Path) -> None:
    defaults_file: Path = editable_config_dir / "defaults.yaml"
    defaults_file.write_text(
        data=defaults_file.read_text(encoding="utf-8").replace("compression: 3", "compression: 7"),
        encoding="utf-8",
    )

    with pytest.raises(expected_exception=ValueError, match="outside redis_rules"):
        reject_inconsistent_config(clusters=[])


def test_a_database_list_without_the_fields_the_delete_check_reads_is_refused(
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
        reject_inconsistent_config(clusters=[])
