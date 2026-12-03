import pytest
from pydantic import SecretStr

from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.exceptions.planning import NoMatchingClusterError
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.planning.placement import SitePlacement, resolve_cluster


def cluster(
    *,
    fqdn: str,
    cluster_type: ClusterType = ClusterType.GENERIC,
    environment: Environment = Environment.PROD,
    network: str = "net-a",
    site: str = "ny",
) -> ConfiguredCluster:
    return ConfiguredCluster(
        fqdn=fqdn,
        network=network,
        environment=environment,
        site=site,
        type=cluster_type,
        api_url=f"https://{fqdn}:9443",
        credentials=ClusterCredentials(username="admin", password=SecretStr("secret")),
        default_user_password=SecretStr("default-user-secret"),
        database_override_levels=[],
    )


def placement(*, requested_cluster: str = "generic") -> SitePlacement:
    return SitePlacement(environment=Environment.PROD, network="net-a", site="ny", cluster=requested_cluster)


def test_a_generic_cluster_does_not_answer_a_request_for_its_fqdn() -> None:
    with pytest.raises(expected_exception=NoMatchingClusterError):
        resolve_cluster(
            clusters=[cluster(fqdn="orders.net-a")], placement=placement(requested_cluster="orders.net-a")
        )


def test_a_cluster_requested_by_fqdn_must_be_dedicated_and_at_the_requested_site() -> None:
    wanted: ConfiguredCluster = cluster(fqdn="orders.net-a", cluster_type=ClusterType.DEDICATED)
    clusters: list[ConfiguredCluster] = [
        cluster(fqdn="orders.net-a", cluster_type=ClusterType.DEDICATED, environment=Environment.DEV),
        cluster(fqdn="orders.net-a", cluster_type=ClusterType.DEDICATED, network="net-b"),
        cluster(fqdn="orders.net-a", cluster_type=ClusterType.DEDICATED, site="tlv"),
        cluster(fqdn="c1.net-a"),
        wanted,
    ]

    assert resolve_cluster(clusters=clusters, placement=placement(requested_cluster="orders.net-a")) == wanted


def test_a_generic_placement_takes_the_only_generic_cluster_at_the_site() -> None:
    generic: ConfiguredCluster = cluster(fqdn="c1.net-a")
    clusters: list[ConfiguredCluster] = [
        cluster(fqdn="orders.net-a", cluster_type=ClusterType.DEDICATED),
        generic,
    ]

    assert resolve_cluster(clusters=clusters, placement=placement()) == generic


@pytest.mark.parametrize(
    argnames="requested_placement",
    argvalues=[
        pytest.param(placement(), id="generic"),
        pytest.param(placement(requested_cluster="orders.net-a"), id="dedicated"),
    ],
)
def test_a_placement_without_a_configured_cluster_is_refused(requested_placement: SitePlacement) -> None:
    with pytest.raises(expected_exception=NoMatchingClusterError):
        resolve_cluster(clusters=[cluster(fqdn="c1.net-a", site="tlv")], placement=requested_placement)


def test_several_generic_clusters_at_a_site_cannot_be_chosen_yet() -> None:
    with pytest.raises(expected_exception=ConfigurationError):
        resolve_cluster(clusters=[cluster(fqdn="c1.net-a"), cluster(fqdn="c2.net-a")], placement=placement())
