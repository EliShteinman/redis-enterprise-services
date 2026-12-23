from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import JsonValue
from tests.unit.steps.crdb.conftest import crdbs_returning

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.dtos.cluster.crdb_database_config import CrdbDatabaseConfig, CrdbTag
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot
from redis_enterprise_services.exceptions.cluster import ValuesNotHeldError
from redis_enterprise_services.steps.crdb.read_crdb import ReadCrdbInput, ReadCrdbStep

SENT: dict[str, JsonValue] = {
    "name": "orders",
    "replication": False,
    "tags": [{"key": "owner", "value": "team-a"}],
    "authentication_redis_pass": "secret-pass",
}

SENT_CONFIG: CrdbDatabaseConfig = CrdbDatabaseConfig.model_validate(obj=SENT)
SENT_SETTINGS: CrdbCreationSettings = CrdbCreationSettings(
    causal_consistency=False, encryption=False, compression=3
)
STORED_SETTINGS: dict[str, JsonValue] = {"causal_consistency": False, "encryption": False, "compression": 3}


def crdb_with(*, default_db_config: dict[str, JsonValue], settings: dict[str, JsonValue]) -> Crdb:
    return Crdb.model_validate(
        obj={
            "guid": "g",
            "name": "orders",
            "default_db_config": default_db_config,
            "causal_consistency": settings["causal_consistency"],
            "encryption": settings["encryption"],
            "instances": [
                {
                    "id": 1,
                    "cluster": {"url": "https://cluster-a:9443"},
                    "compression": settings["compression"],
                }
            ],
        }
    )


def read_with(
    *,
    stored: dict[str, JsonValue],
    settings: dict[str, JsonValue] = STORED_SETTINGS,
    expected_config: CrdbDatabaseConfig | None = SENT_CONFIG,
    expected_settings: CrdbCreationSettings | None = SENT_SETTINGS,
) -> CrdbConfigSnapshot:
    repository: MagicMock = create_autospec(spec=RestCrdbRepository, instance=True)
    repository.read.return_value = crdb_with(default_db_config=stored, settings=settings)
    kept: list[CrdbConfigSnapshot] = []
    ReadCrdbStep(
        crdbs=crdbs_returning(repository),
    ).execute(
        step_input=ReadCrdbInput(
            coordinator=ClusterAddress(network="net-a", api_url="https://cluster-a:9443"),
            guid="g",
            expected_config=expected_config,
            expected_settings=expected_settings,
        ),
        keep_result=lambda result: kept.append(result),
    )
    return kept[0]


def test_tags_the_cluster_marked_as_not_system_still_match_what_was_sent() -> None:
    stored: dict[str, JsonValue] = {
        **SENT,
        "tags": [{"isSystem": False, "key": "owner", "value": "team-a"}],
        "port": 12000,
    }

    assert read_with(stored=stored).default_db_config.tags == [
        CrdbTag(key="owner", value="team-a", is_system=False)
    ]


def test_the_crdb_settings_are_kept_without_secrets() -> None:
    assert "secret-pass" not in read_with(stored={**SENT, "port": 12000}).model_dump_json()


def test_a_sent_field_the_crdb_does_not_hold_is_values_not_held() -> None:
    with pytest.raises(expected_exception=ValuesNotHeldError):
        read_with(stored={key: value for key, value in SENT.items() if key != "replication"})


@pytest.mark.parametrize(
    argnames="changed",
    argvalues=[{"causal_consistency": True}, {"encryption": None}, {"compression": 6}],
)
def test_a_sync_setting_the_crdb_does_not_hold_as_sent_is_values_not_held(
    changed: dict[str, JsonValue],
) -> None:
    with pytest.raises(expected_exception=ValuesNotHeldError):
        read_with(stored=SENT, settings={**STORED_SETTINGS, **changed})


def test_a_read_without_expectations_reports_the_settings_the_crdb_holds() -> None:
    snapshot: CrdbConfigSnapshot = read_with(
        stored=SENT,
        settings={"causal_consistency": True, "encryption": True, "compression": 6},
        expected_config=None,
        expected_settings=None,
    )

    assert (
        snapshot.causal_consistency,
        snapshot.encryption,
        [i.compression for i in snapshot.instances],
    ) == (
        True,
        True,
        [6],
    )
