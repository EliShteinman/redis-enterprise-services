from pydantic import SecretStr

from redis_enterprise_services.creation.active_active_creation_result import crdb_instance_of_cluster
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbInstanceSettings
from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster

CLUSTER: ConfiguredCluster = ConfiguredCluster(
    fqdn="cluster-a.example.com",
    network="net-a",
    environment=Environment.PROD,
    site="ny",
    type=ClusterType.GENERIC,
    api_url="https://cluster-a.example.com",
    credentials=ClusterCredentials(username="admin", password=SecretStr("secret")),
    database_override_levels=[],
    default_user_password=SecretStr("default-user-secret"),
)


def test_an_instance_is_matched_to_its_cluster_by_the_same_url_written_differently() -> None:
    instance: CrdbInstanceSettings = CrdbInstanceSettings(
        cluster_url="https://Cluster-A.example.com:443", id=1, compression=6
    )

    assert crdb_instance_of_cluster(cluster=CLUSTER, instances=[instance]) == instance
