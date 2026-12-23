import pytest
from pydantic import JsonValue

from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb, CrdbInstance, CrdbInstanceCluster
from redis_enterprise_services.dtos.cluster.crdb_database_config import CrdbDatabaseConfig
from redis_enterprise_services.dtos.cluster.crdb_site_database import CrdbSiteDatabase
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.exceptions.base import DivergedField, SiteValue
from redis_enterprise_services.exceptions.planning import SitesDivergedError
from redis_enterprise_services.planning.update.sites_comparison import (
    SiteSettings,
    diverged_fields,
    ensure_sites_hold_the_stored_settings,
)

URLS: list[str] = ["https://cluster-a.net-a:9443", "https://cluster-b.net-a:9443"]
LOCAL_VALUES: dict[str, JsonValue] = {
    "memory_size": 104857600,
    "replication": False,
    "shards_count": 2,
    "data_persistence": "disabled",
    "aof_policy": "appendfsync-every-sec",
    "snapshot_policy": [],
    "eviction_policy": "noeviction",
    "shards_placement": "dense",
    "proxy_policy": "all-nodes",
    "slave_ha": False,
    "version": "8.4.0",
    "sharding": True,
    "shard_key_regex": [{"regex": "(?<tag>.*)"}],
    "crdt_causal_consistency": False,
}
STORED_VALUES: CrdbDatabaseConfig = CrdbDatabaseConfig(
    memory_size=104857600, shards_count=2, eviction_policy="noeviction", version="8.4"
)
NO_OVERRIDES: DatabaseFields = DatabaseFields()


def crdb(*, compressions: tuple[int, int] = (3, 3), overrides: DatabaseFields = NO_OVERRIDES) -> Crdb:
    return Crdb(
        guid="d71cefce-4e31-41fd-b654-37cbb2f39a01",
        name="orders",
        default_db_config=STORED_VALUES,
        causal_consistency=False,
        encryption=False,
        instances=[
            CrdbInstance(
                id=number,
                cluster=CrdbInstanceCluster(url=url),
                compression=compression,
                db_config=overrides,
            )
            for number, (url, compression) in enumerate(zip(URLS, compressions, strict=True), start=1)
        ],
    )


def sites(*changed_values: dict[str, JsonValue]) -> list[SiteSettings]:
    return [
        SiteSettings(
            cluster_url=url,
            instance_id=number,
            database=CrdbSiteDatabase.model_validate(obj={**LOCAL_VALUES, **changed}),
        )
        for number, (url, changed) in enumerate(zip(URLS, changed_values, strict=True), start=1)
    ]


def test_sites_as_the_creation_left_them_pass() -> None:
    ensure_sites_hold_the_stored_settings(database_name="orders", crdb=crdb(), sites=sites({}, {}))


def test_a_policy_left_from_another_persistence_mode_is_not_a_difference() -> None:
    ensure_sites_hold_the_stored_settings(
        database_name="orders", crdb=crdb(), sites=sites({}, {"aof_policy": "appendfsync-always"})
    )


@pytest.mark.parametrize(
    argnames=("stored", "on_sites", "field"),
    argvalues=[
        pytest.param(crdb(), sites({}, {"slave_ha": True}), "slave_ha", id="one_site"),
        pytest.param(
            crdb(),
            sites({"eviction_policy": "allkeys-lru"}, {"eviction_policy": "allkeys-lru"}),
            "eviction_policy",
            id="every_site_against_the_stored_value",
        ),
        pytest.param(
            crdb(overrides=DatabaseFields(shards_count=2)), sites({}, {}), "shards_count", id="an_override"
        ),
        pytest.param(crdb(compressions=(3, 6)), sites({}, {}), "compression", id="compression"),
        pytest.param(
            crdb(),
            sites({}, {"crdt_causal_consistency": True}),
            "causal_consistency",
            id="causal_consistency",
        ),
    ],
)
def test_a_setting_that_a_patch_would_not_bring_to_every_site_is_diverged(
    stored: Crdb, on_sites: list[SiteSettings], field: str
) -> None:
    assert [item.field for item in diverged_fields(crdb=stored, sites=on_sites)] == [field]


def test_a_diverged_field_shows_the_stored_value_and_the_value_of_every_site() -> None:
    with pytest.raises(expected_exception=SitesDivergedError) as raised:
        ensure_sites_hold_the_stored_settings(
            database_name="orders", crdb=crdb(), sites=sites({}, {"eviction_policy": "allkeys-lru"})
        )

    assert raised.value.diverged_fields == [
        DivergedField(
            field="eviction_policy",
            stored="noeviction",
            sites=[
                SiteValue(cluster_url=URLS[0], value="noeviction"),
                SiteValue(cluster_url=URLS[1], value="allkeys-lru"),
            ],
        )
    ]
