from pydantic import SecretStr

from redis_enterprise_services.commands.database_results import site_cluster_result
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseEndpoint, DatabaseFields
from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.operations.results.database_result import DatabaseClusterResult

CLUSTER: ConfiguredCluster = ConfiguredCluster(
    fqdn="a",
    network="net-a",
    environment=Environment.PROD,
    site="NY",
    type=ClusterType.GENERIC,
    api_url="https://a:9443",
    credentials=ClusterCredentials(username="admin", password=SecretStr("secret")),
    default_user_password=SecretStr("from-the-configuration"),
    database_override_levels=[],
)
DATABASE: DatabaseFields = DatabaseFields(
    uid=7,
    name="orders",
    status="active",
    endpoints=[DatabaseEndpoint(dns_name="redis-12000.a", port=12000, addr=["10.0.0.5"])],
    memory_size=100,
    version="8.4.0",
    replication=False,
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
    authentication_redis_pass="from-the-cluster",
)


def test_the_result_shows_the_default_user_password_the_cluster_returned() -> None:
    result: DatabaseClusterResult = site_cluster_result(
        cluster=CLUSTER, database_fields=DATABASE, permissions=[]
    )

    assert result.db.default_user_password == "from-the-cluster"
