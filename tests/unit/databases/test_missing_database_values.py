import pytest

from redis_enterprise_services.databases.missing_database_values import missing_database_values
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseEndpoint, DatabaseFields

ENDPOINT: DatabaseEndpoint = DatabaseEndpoint(dns_name="d", port=12000, addr=["10.0.0.1"])
COMPLETE: DatabaseFields = DatabaseFields(
    uid=7,
    name="orders",
    status="active",
    endpoints=[ENDPOINT],
    memory_size=100,
    version="8.4",
    replication=True,
    sharding=False,
    shards_count=1,
    shard_key_regex=[],
    data_persistence="disabled",
    aof_policy="appendfsync-every-sec",
    snapshot_policy=[],
    eviction_policy="noeviction",
    shards_placement="dense",
    proxy_policy="single",
    slave_ha=False,
)


def test_a_complete_database_misses_nothing() -> None:
    assert missing_database_values(values=COMPLETE) == []


@pytest.mark.parametrize(
    argnames=("changed", "missing"),
    argvalues=[
        pytest.param({"memory_size": None}, "memory_size", id="a_creation_field"),
        pytest.param({"endpoints": []}, "endpoints", id="no_endpoints"),
        pytest.param(
            {"endpoints": [ENDPOINT.model_copy(update={"port": None})]}, "endpoints[0].port", id="no_port"
        ),
        pytest.param(
            {"endpoints": [ENDPOINT.model_copy(update={"addr": []})]}, "endpoints[0].addr", id="no_address"
        ),
    ],
)
def test_a_value_the_cluster_left_out_is_missing(changed: dict[str, object], missing: str) -> None:
    assert missing_database_values(values=COMPLETE.model_copy(update=changed)) == [missing]
