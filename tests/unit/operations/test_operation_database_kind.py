import pytest

from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveDatabaseResult,
    AnyDatabaseResult,
)
from redis_enterprise_services.operations.results.database_result import DatabaseResult

SETTINGS: dict[str, object] = {
    "name": "orders",
    "memory_size": 1,
    "version": "8.4.0",
    "replication": True,
    "sharding": False,
    "shards_count": 1,
    "shard_key_regex": [],
    "data_persistence": "disabled",
    "aof_policy": "appendfsync-every-sec",
    "snapshot_policy": [],
    "eviction_policy": "noeviction",
    "shards_placement": "dense",
    "proxy_policy": "single",
    "slave_ha": False,
}
CLUSTER: dict[str, object] = {
    "cluster": "cluster-a.net-a",
    "cluster_url": "https://cluster-a.net-a:9443",
    "network": "net-a",
    "site": "NY",
    "environment": "PROD",
    "access": {
        "endpoints": [{"dns_name": "redis-12000.cluster-a.net-a", "port": 12000, "addr": ["10.0.0.5"]}]
    },
    "db": {"db_uid": 7, "settings": SETTINGS, "permissions": []},
}
CRDB: dict[str, object] = {
    "guid": "d71cefce-4e31-41fd-b654-37cbb2f39a01",
    "causal_consistency": False,
    "encryption": False,
    "featureset_version": 12,
    "protocol_version": 1,
    "default_db_config": {"name": "orders", "memory_size": 1},
}
SINGLE_SITE: dict[str, object] = {
    "kind": "single_site",
    "name": "orders",
    "memory_size": 1,
    "cluster": CLUSTER,
}
ACTIVE_ACTIVE: dict[str, object] = {
    "kind": "active_active",
    "name": "orders",
    "memory_size": 1,
    "crdb": CRDB,
    "clusters": [{**CLUSTER, "instance_id": 1, "compression": 3}],
}


def succeeded_operation(*, database: dict[str, object]) -> Operation:
    return Operation.model_validate({"trace_id": "trace-1", "status": "succeeded", "database": database})


@pytest.mark.parametrize(
    argnames=("database", "result_model"),
    argvalues=[
        pytest.param(SINGLE_SITE, DatabaseResult, id="single_site"),
        pytest.param(ACTIVE_ACTIVE, ActiveActiveDatabaseResult, id="active_active"),
    ],
)
def test_the_kind_of_a_database_chooses_its_result_model(
    database: dict[str, object], result_model: type[AnyDatabaseResult]
) -> None:
    assert isinstance(succeeded_operation(database=database).database, result_model)
