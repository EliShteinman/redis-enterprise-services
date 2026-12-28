from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.keys import (
    CRDB_STEP_KEY,
    DATABASE_STEP_KEY,
    PERMISSIONS_STEP_KEY,
    acl_step_key,
    role_step_key,
    user_step_key,
)
from redis_enterprise_services.planning.site import Site, SiteKeys, Sites
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec


class UserResourceNaming:
    def __init__(self, *, settings: UserResourcesSettings) -> None:
        self._settings: UserResourcesSettings = settings

    def acl_name(self, *, database_name: str, user_name: str) -> str:
        return self._settings.acl_name_template.format(database=database_name, user=user_name)

    def role_name(self, *, database_name: str, user_name: str) -> str:
        return self._settings.role_name_template.format(database=database_name, user=user_name)


class UserResource(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    kind: ClusterResourceKind
    name: str
    step_key: str


class UserResources(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    acl: UserResource
    role: UserResource
    user: UserResource

    @property
    def in_creation_order(self) -> list[UserResource]:
        return [self.acl, self.role, self.user]


class SiteUserResources(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    site: Site
    resources_of_users: list[UserResources]


class PlannedResource(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    step_key: str
    cluster_url: str
    resource_type: ClusterResourceKind
    name: str
    uid_step_key: str


def resources_of_users(
    *, resource_naming: UserResourceNaming, spec: DatabaseSpec, keys: SiteKeys
) -> list[UserResources]:
    return resources_of_named_users(
        resource_naming=resource_naming,
        database_name=spec.database.name,
        user_names=[user.name for user in spec.users],
        keys=keys,
    )


def resources_of_named_users(
    *, resource_naming: UserResourceNaming, database_name: str, user_names: list[str], keys: SiteKeys
) -> list[UserResources]:
    return [
        user_resources(
            resource_naming=resource_naming, database_name=database_name, user_name=user_name, keys=keys
        )
        for user_name in user_names
    ]


def user_resources_on_every_site(
    *, resource_naming: UserResourceNaming, spec: DatabaseSpec, sites: Sites
) -> list[SiteUserResources]:
    return [
        SiteUserResources(
            site=site,
            resources_of_users=resources_of_users(resource_naming=resource_naming, spec=spec, keys=site.keys),
        )
        for site in sites.members
    ]


def user_resources(
    *, resource_naming: UserResourceNaming, database_name: str, user_name: str, keys: SiteKeys
) -> UserResources:
    return UserResources(
        acl=UserResource(
            kind=ClusterResourceKind.ACL,
            name=resource_naming.acl_name(database_name=database_name, user_name=user_name),
            step_key=keys.of(step_key=acl_step_key(user_name=user_name)),
        ),
        role=UserResource(
            kind=ClusterResourceKind.ROLE,
            name=resource_naming.role_name(database_name=database_name, user_name=user_name),
            step_key=keys.of(step_key=role_step_key(user_name=user_name)),
        ),
        user=UserResource(
            kind=ClusterResourceKind.USER,
            name=user_name,
            step_key=keys.of(step_key=user_step_key(user_name=user_name)),
        ),
    )


def planned_single_site_creation(
    *, spec: DatabaseSpec, resource_naming: UserResourceNaming, site: Site
) -> list[PlannedResource]:
    return [
        planned_database(spec=spec, cluster=site.cluster),
        *planned_users(spec=spec, resource_naming=resource_naming, site=site),
        *planned_permissions(spec=spec, cluster=site.cluster, uid_step_key=DATABASE_STEP_KEY),
    ]


def planned_active_active_creation(
    *, spec: DatabaseSpec, resource_naming: UserResourceNaming, sites: Sites
) -> list[PlannedResource]:
    coordinator: ConfiguredCluster = sites.coordinator.cluster
    return [
        planned_crdb(spec=spec, coordinator=coordinator),
        *planned_users_on_every_site(spec=spec, resource_naming=resource_naming, sites=sites),
        *planned_permissions(spec=spec, cluster=coordinator, uid_step_key=CRDB_STEP_KEY),
    ]


def planned_database(*, spec: DatabaseSpec, cluster: ConfiguredCluster) -> PlannedResource:
    return PlannedResource(
        step_key=DATABASE_STEP_KEY,
        cluster_url=cluster.api_url,
        resource_type=ClusterResourceKind.DATABASE,
        name=spec.database.name,
        uid_step_key=DATABASE_STEP_KEY,
    )


def planned_crdb(*, spec: DatabaseSpec, coordinator: ConfiguredCluster) -> PlannedResource:
    return PlannedResource(
        step_key=CRDB_STEP_KEY,
        cluster_url=coordinator.api_url,
        resource_type=ClusterResourceKind.CRDB,
        name=spec.database.name,
        uid_step_key=CRDB_STEP_KEY,
    )


def planned_users_on_every_site(
    *, spec: DatabaseSpec, resource_naming: UserResourceNaming, sites: Sites
) -> list[PlannedResource]:
    return [
        planned
        for site in sites.members
        for planned in planned_users(spec=spec, resource_naming=resource_naming, site=site)
    ]


def planned_users(
    *, spec: DatabaseSpec, resource_naming: UserResourceNaming, site: Site
) -> list[PlannedResource]:
    return [
        PlannedResource(
            step_key=resource.step_key,
            cluster_url=site.cluster.api_url,
            resource_type=resource.kind,
            name=resource.name,
            uid_step_key=resource.step_key,
        )
        for resources in resources_of_users(resource_naming=resource_naming, spec=spec, keys=site.keys)
        for resource in resources.in_creation_order
    ]


def planned_permissions(
    *, spec: DatabaseSpec, cluster: ConfiguredCluster, uid_step_key: str
) -> list[PlannedResource]:
    if not spec.users:
        return []
    return [
        PlannedResource(
            step_key=PERMISSIONS_STEP_KEY,
            cluster_url=cluster.api_url,
            resource_type=ClusterResourceKind.PERMISSIONS,
            name=spec.database.name,
            uid_step_key=uid_step_key,
        )
    ]
