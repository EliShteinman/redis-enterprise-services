from unittest.mock import MagicMock, create_autospec
from uuid import UUID

import pytest
from pydantic import SecretStr

from redis_enterprise_services.config.defaults.request_limits_settings import RequestLimitsSettings
from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.exceptions.planning import DuplicateSitesError, MixedNetworksError
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.planning.creation.name_availability import NameAvailability
from redis_enterprise_services.planning.creation.request_rules import DesiredUsersRules
from redis_enterprise_services.planning.site_change.site_addition import SiteAddition
from redis_enterprise_services.planning.site_change.site_addition_planner import SiteAdditionPlanner
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.planning.user_resources import UserResourceNaming
from redis_enterprise_services.site_change.crdb_site_addition import CrdbSiteAddition
from redis_enterprise_services.site_change.requests.add_crdb_site_request import AddCrdbSiteRequest

NAMING: UserResourceNaming = UserResourceNaming(settings=UserResourcesSettings.load())


def cluster(*, name: str, network: str = "net-a") -> ConfiguredCluster:
    return ConfiguredCluster(
        fqdn=f"cluster-{name}.{network}",
        network=network,
        environment=Environment.PROD,
        site=name,
        type=ClusterType.GENERIC,
        api_url=f"https://cluster-{name}.{network}:9443",
        credentials=ClusterCredentials(username="admin", password=SecretStr("secret")),
        default_user_password=SecretStr("default-secret"),
        database_override_levels=[],
    )


CLUSTERS: list[ConfiguredCluster] = [
    cluster(name="a"),
    cluster(name="b"),
    cluster(name="c"),
    cluster(name="d", network="net-b"),
]
TREE: CrdbTree = CrdbTree(
    crdb_guid=UUID("d71cefce-4e31-41fd-b654-37cbb2f39a01"),
    name="orders",
    sites=[
        SiteTree(cluster="cluster-a.net-a", instance_id=1, db_uid=3, permissions=[]),
        SiteTree(cluster="cluster-b.net-a", instance_id=2, db_uid=5, permissions=[]),
    ],
)
USERS: list[DesiredUser] = [DesiredUser(name="app", acl_rule="+@all ~orders:*", password="N3w-Passw0rd")]


def addition(*, name_availability: MagicMock | None = None) -> CrdbSiteAddition:
    return CrdbSiteAddition(
        clusters=CLUSTERS,
        users_rules=DesiredUsersRules(resource_naming=NAMING, limits=RequestLimitsSettings()),
        tree_check=create_autospec(spec=CrdbTreeCheck, instance=True),
        name_availability=name_availability or create_autospec(spec=NameAvailability, instance=True),
        resource_naming=NAMING,
        planner=create_autospec(spec=SiteAdditionPlanner, instance=True),
    )


def request_adding(*, fqdn: str) -> AddCrdbSiteRequest:
    return AddCrdbSiteRequest(crdb=TREE, cluster=fqdn, users=USERS)


def test_a_cluster_on_the_network_of_the_sites_is_prepared_as_the_new_site() -> None:
    prepared: SiteAddition = addition().prepare(request=request_adding(fqdn="cluster-c.net-a"))

    assert [site.cluster.fqdn for site in prepared.all_sites.members] == [
        "cluster-a.net-a",
        "cluster-b.net-a",
        "cluster-c.net-a",
    ]


def test_a_cluster_that_is_already_a_site_is_refused() -> None:
    with pytest.raises(DuplicateSitesError):
        addition().prepare(request=request_adding(fqdn="cluster-b.net-a"))


def test_a_cluster_on_another_network_is_refused() -> None:
    with pytest.raises(MixedNetworksError):
        addition().prepare(request=request_adding(fqdn="cluster-d.net-b"))


def test_a_step_on_the_new_site_belongs_to_the_new_cluster() -> None:
    prepared: SiteAddition = addition().prepare(request=request_adding(fqdn="cluster-c.net-a"))

    assert addition().cluster_of_step(prepared=prepared, step_key="cluster-c.net-a/acl/app").fqdn == (
        "cluster-c.net-a"
    )


def test_only_the_new_cluster_is_checked_for_the_database_and_user_names() -> None:
    name_availability: MagicMock = create_autospec(spec=NameAvailability, instance=True)
    kind: CrdbSiteAddition = addition(name_availability=name_availability)

    kind.check_before_start(prepared=kind.prepare(request=request_adding(fqdn="cluster-c.net-a")))

    checked: dict[str, list[str]] = {
        cluster.fqdn: [
            requested.name for requested in name_availability.ensure_free.call_args.kwargs["names"]
        ]
        for cluster in name_availability.ensure_free.call_args.kwargs["clusters"]
    }
    assert checked == {
        "cluster-c.net-a": [
            "orders",
            NAMING.acl_name(database_name="orders", user_name="app"),
            NAMING.role_name(database_name="orders", user_name="app"),
            "app",
        ]
    }
