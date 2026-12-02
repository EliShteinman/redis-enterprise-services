from typing import Any
from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import SecretStr

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.consts.resource_apis import ACL_API, DATABASE_API, ROLE_API, USER_API
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.dtos.cluster.cluster_objects import ClusterObject
from redis_enterprise_services.enums.cluster import (
    ClusterResourceKind,
    ClusterType,
    Environment,
    RoleManagement,
)
from redis_enterprise_services.exceptions.planning import NameTakenError
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.models.resource_api import ResourceApi
from redis_enterprise_services.planning.name_availability import (
    NameAvailability,
    RequestedName,
    requested_names,
)
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec, DatabaseUserSpec
from redis_enterprise_services.resources.creation_body_builder import spec_creation_body
from redis_enterprise_services.resources.resource_kind import ResourceKind
from redis_enterprise_services.steps.cluster_resources import ClusterResourcesOpener


class CountingLister:
    def __init__(self, *, url_name_pairs: set[tuple[str, str]]) -> None:
        self._url_name_pairs: set[tuple[str, str]] = url_name_pairs
        self.calls: int = 0

    def list_objects_on(self, *, address: ClusterAddress) -> list[ClusterObject]:
        self.calls += 1
        return [
            ClusterObject(uid=1, name=name, fields={"uid": 1, "name": name})
            for url, name in sorted(self._url_name_pairs)
            if url == address.api_url
        ]


ADMIN: ClusterCredentials = ClusterCredentials(username="admin", password=SecretStr("secret"))


def cluster(*, fqdn: str) -> ConfiguredCluster:
    return ConfiguredCluster(
        fqdn=fqdn,
        network="net-a",
        environment=Environment.PROD,
        site="ny",
        type=ClusterType.GENERIC,
        api_url=f"https://{fqdn}",
        credentials=ADMIN,
        default_user_password=SecretStr("default-user-secret"),
        database_override_levels=[],
    )


C1: ConfiguredCluster = cluster(fqdn="c1")
C2: ConfiguredCluster = cluster(fqdn="c2")
NAMES: list[RequestedName] = [
    RequestedName(kind=ClusterResourceKind.DATABASE, name="orders"),
    RequestedName(kind=ClusterResourceKind.USER, name="app"),
]


RESOURCE_KINDS: dict[ClusterResourceKind, ResourceKind[Any]] = {
    ClusterResourceKind.DATABASE: ResourceKind(api=DATABASE_API, build_body=spec_creation_body),
    ClusterResourceKind.ACL: ResourceKind(api=ACL_API, build_body=spec_creation_body),
    ClusterResourceKind.ROLE: ResourceKind(api=ROLE_API, build_body=spec_creation_body),
    ClusterResourceKind.USER: ResourceKind(api=USER_API, build_body=spec_creation_body),
}


def clusters_listing(*, lister_by_kind: dict[ClusterResourceKind, CountingLister]) -> MagicMock:
    lister_by_api: dict[ResourceApi, CountingLister] = {
        RESOURCE_KINDS[kind].api: lister for kind, lister in lister_by_kind.items()
    }

    def opened(*, address: ClusterAddress) -> MagicMock:
        resources: MagicMock = MagicMock()

        def of_kind(*, kind: ResourceKind[Any]) -> MagicMock:
            repository: MagicMock = MagicMock()
            repository.list_objects.side_effect = lambda: lister_by_api[kind.api].list_objects_on(
                address=address
            )
            return repository

        resources.of_kind.side_effect = of_kind
        return resources

    clusters: MagicMock = create_autospec(spec=ClusterResourcesOpener, instance=True)
    clusters.open.side_effect = opened
    return clusters


def availability(
    *, database_url_name_pairs: set[tuple[str, str]], user_lister: CountingLister
) -> NameAvailability:
    return NameAvailability(
        resource_kinds=RESOURCE_KINDS,
        cluster_resources=clusters_listing(
            lister_by_kind={
                ClusterResourceKind.DATABASE: CountingLister(url_name_pairs=database_url_name_pairs),
                ClusterResourceKind.ACL: CountingLister(url_name_pairs=set()),
                ClusterResourceKind.ROLE: CountingLister(url_name_pairs=set()),
                ClusterResourceKind.USER: user_lister,
            }
        ),
    )


def test_names_missing_from_every_cluster_are_free() -> None:
    assert (
        availability(
            database_url_name_pairs=set(), user_lister=CountingLister(url_name_pairs=set())
        ).find_taken_names(clusters=[C1, C2], requested_names=NAMES)
        == []
    )


def test_each_taken_name_is_reported_with_its_cluster() -> None:
    name_availability: NameAvailability = availability(
        database_url_name_pairs={("https://c2", "orders")},
        user_lister=CountingLister(url_name_pairs={("https://c1", "app")}),
    )

    assert [
        taken_name.describe()
        for taken_name in name_availability.find_taken_names(clusters=[C1, C2], requested_names=NAMES)
    ] == ["user app exists on c1", "database orders exists on c2"]


def test_each_kind_is_listed_once_per_cluster() -> None:
    users: CountingLister = CountingLister(url_name_pairs=set())
    names: list[RequestedName] = [
        RequestedName(kind=ClusterResourceKind.USER, name=name) for name in ("app", "report", "audit")
    ]

    availability(database_url_name_pairs=set(), user_lister=users).find_taken_names(
        clusters=[C1, C2], requested_names=names
    )

    assert users.calls == 2


def test_a_name_is_looked_up_only_among_its_own_kind() -> None:
    name_availability: NameAvailability = availability(
        database_url_name_pairs={("https://c1", "app")}, user_lister=CountingLister(url_name_pairs=set())
    )

    assert name_availability.find_taken_names(clusters=[C1], requested_names=NAMES) == []


def test_a_taken_name_refuses_the_request() -> None:
    with pytest.raises(expected_exception=NameTakenError):
        availability(
            database_url_name_pairs={("https://c1", "orders")},
            user_lister=CountingLister(url_name_pairs=set()),
        ).ensure_free(clusters=[C1], requested_names=NAMES)


def test_the_requested_names_are_the_database_then_each_users_acl_role_and_user() -> None:
    naming: UserResourceNaming = UserResourceNaming(
        settings=UserResourcesSettings(
            acl_name_template="{database}-{user}-acl",
            role_name_template="{database}-{user}-role",
            role_management=RoleManagement.DB_VIEWER,
        )
    )
    spec: DatabaseSpec = DatabaseSpec(
        database=NewDatabase(name="orders", memory_size=104857600),
        users=[DatabaseUserSpec(name="app", password="p1-passw0rd", acl_rule="+@all")],
    )

    assert [(name.kind, name.name) for name in requested_names(spec=spec, resource_naming=naming)] == [
        ("database", "orders"),
        ("acl", "orders-app-acl"),
        ("role", "orders-app-role"),
        ("user", "app"),
    ]
