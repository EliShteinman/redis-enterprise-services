import pytest
from pydantic import JsonValue

from redis_enterprise_services.crdbs.crdb_settings import CrdbSettings, held_settings, settings_change
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.dtos.cluster.crdb_database_config import CrdbDatabaseConfig
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.models.crdb_values import CrdbValues


@pytest.mark.parametrize(
    argnames=("settings", "body"),
    argvalues=[
        pytest.param(
            CrdbSettings(
                database=DatabaseFields(memory_size=5),
                crdb=CrdbValues(causal_consistency=True, compression=0),
            ),
            {
                "default_db_config": {"memory_size": 5},
                "causal_consistency": True,
                "instances": [{"id": 1, "compression": 0}, {"id": 2, "compression": 0}],
            },
            id="compression_per_instance_and_never_a_db_config",
        ),
        pytest.param(
            CrdbSettings(crdb=CrdbValues(encryption=False)), {"encryption": False}, id="only_what_changes"
        ),
    ],
)
def test_each_setting_is_sent_where_the_cluster_applies_it(
    settings: CrdbSettings, body: dict[str, JsonValue]
) -> None:
    assert (
        settings_change(settings=settings, instance_ids=[1, 2]).model_dump(mode="json", exclude_none=True)
        == body
    )


def test_a_field_the_crdb_does_not_store_is_read_from_the_local_database() -> None:
    held: CrdbSettings = held_settings(
        crdb=Crdb(guid="g", name="orders", default_db_config=CrdbDatabaseConfig(memory_size=5), instances=[]),
        local=DatabaseFields(memory_size=9, slave_ha=True, replication=True),
        wanted=CrdbSettings(database=DatabaseFields(memory_size=7, slave_ha=False)),
    )

    assert held == CrdbSettings(database=DatabaseFields(memory_size=5, slave_ha=True))
