import pytest
from pydantic import SecretStr

from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.planning.site import Sites


def cluster(*, fqdn: str) -> ConfiguredCluster:
    return ConfiguredCluster(
        fqdn=fqdn,
        network="net-a",
        environment=Environment.DEV,
        site="NY",
        type=ClusterType.GENERIC,
        api_url=f"https://{fqdn}:9443",
        credentials=ClusterCredentials(username="admin", password=SecretStr("secret")),
        default_user_password=SecretStr("default-secret"),
        database_override_levels=[],
    )


SITES: Sites = Sites.of_crdb(clusters=[cluster(fqdn="a.net"), cluster(fqdn="a.net2")])


@pytest.mark.parametrize(
    argnames=("step_key", "fqdn"),
    argvalues=[
        ("a.net2/acl/app", "a.net2"),
        ("a.net/acl/app", "a.net"),
        ("crdb", "a.net"),
    ],
)
def test_a_step_belongs_to_the_site_whose_prefix_it_has_and_otherwise_to_the_coordinator(
    step_key: str, fqdn: str
) -> None:
    assert SITES.cluster_of_step(step_key=step_key).fqdn == fqdn
