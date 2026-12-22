import pytest

from redis_enterprise_services.databases.database_value_checks import (
    raise_if_values_are_missing,
    raise_if_values_differ,
)
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseEndpoint, DatabaseFields
from redis_enterprise_services.exceptions.cluster import IncompleteClusterObjectError, ValuesNotHeldError

EXPECTED: DatabaseFields = DatabaseFields(memory_size=2048)


def test_a_database_that_differs_from_what_was_set_is_not_holding_its_values() -> None:
    with pytest.raises(ValuesNotHeldError):
        raise_if_values_differ(uid=7, values=DatabaseFields(memory_size=1024), expected_values=EXPECTED)


def test_a_database_holding_what_was_set_passes() -> None:
    raise_if_values_differ(uid=7, values=DatabaseFields(memory_size=2048), expected_values=EXPECTED)


ENDPOINT: DatabaseEndpoint = DatabaseEndpoint(dns_name="d", port=12000, addr=["10.0.0.1"])
COMPLETE: DatabaseFields = DatabaseFields(
    uid=7,
    name="orders",
    status="active",
    endpoints=[ENDPOINT],
    memory_size=100,
    version="8.4.0",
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


def test_a_complete_database_passes() -> None:
    raise_if_values_are_missing(uid=7, values=COMPLETE)


@pytest.mark.parametrize(
    argnames=("changed", "missing"),
    argvalues=[
        pytest.param({"memory_size": None}, "memory_size", id="a_creation_field"),
        pytest.param({"endpoints": []}, "endpoints", id="no_endpoints"),
        pytest.param(
            {"endpoints": [ENDPOINT.model_copy(update={"addr": []})]}, "endpoints.0.addr", id="no_address"
        ),
    ],
)
def test_a_value_the_cluster_left_out_is_named(changed: dict[str, object], missing: str) -> None:
    with pytest.raises(expected_exception=IncompleteClusterObjectError, match=missing):
        raise_if_values_are_missing(uid=7, values=COMPLETE.model_copy(update=changed))
