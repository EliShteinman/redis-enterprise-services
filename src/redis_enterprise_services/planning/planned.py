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
    on_site,
    role_step_key,
    user_step_key,
)
from redis_enterprise_services.planning.placement import coordinator_of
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


class PlannedResource(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ConfiguredCluster
    resource_type: ClusterResourceKind
    name: str
    uid_step_key: str


def user_resources(
    *, resource_naming: UserResourceNaming, database_name: str, user_name: str
) -> UserResources:
    return UserResources(
        acl=UserResource(
            kind=ClusterResourceKind.ACL,
            name=resource_naming.acl_name(database_name=database_name, user_name=user_name),
            step_key=acl_step_key(user_name=user_name),
        ),
        role=UserResource(
            kind=ClusterResourceKind.ROLE,
            name=resource_naming.role_name(database_name=database_name, user_name=user_name),
            step_key=role_step_key(user_name=user_name),
        ),
        user=UserResource(
            kind=ClusterResourceKind.USER, name=user_name, step_key=user_step_key(user_name=user_name)
        ),
    )


def site_user_resources(
    *, resource_naming: UserResourceNaming, database_name: str, user_name: str, cluster_fqdn: str
) -> UserResources:
    resources: UserResources = user_resources(
        resource_naming=resource_naming, database_name=database_name, user_name=user_name
    )
    return UserResources(
        acl=on_site_resource(cluster_fqdn=cluster_fqdn, resource=resources.acl),
        role=on_site_resource(cluster_fqdn=cluster_fqdn, resource=resources.role),
        user=on_site_resource(cluster_fqdn=cluster_fqdn, resource=resources.user),
    )


def on_site_resource(*, cluster_fqdn: str, resource: UserResource) -> UserResource:
    return resource.model_copy(
        update={"step_key": on_site(cluster_fqdn=cluster_fqdn, step_key=resource.step_key)}
    )


def planned_resources_by_step_key(
    *, spec: DatabaseSpec, resource_naming: UserResourceNaming, cluster: ConfiguredCluster
) -> dict[str, PlannedResource]:
    return {
        **planned_database(spec=spec, cluster=cluster),
        **planned_user_resources(spec=spec, resource_naming=resource_naming, cluster=cluster),
        **planned_permissions(spec=spec, cluster=cluster),
    }


def planned_database(*, spec: DatabaseSpec, cluster: ConfiguredCluster) -> dict[str, PlannedResource]:
    return {
        DATABASE_STEP_KEY: PlannedResource(
            cluster=cluster,
            resource_type=ClusterResourceKind.DATABASE,
            name=spec.database.name,
            uid_step_key=DATABASE_STEP_KEY,
        )
    }


def planned_user_resources(
    *, spec: DatabaseSpec, resource_naming: UserResourceNaming, cluster: ConfiguredCluster
) -> dict[str, PlannedResource]:
    return {
        resource.step_key: PlannedResource(
            cluster=cluster, resource_type=resource.kind, name=resource.name, uid_step_key=resource.step_key
        )
        for user in spec.users
        for resource in user_resources(
            resource_naming=resource_naming, database_name=spec.database.name, user_name=user.name
        ).in_creation_order
    }


def planned_permissions(*, spec: DatabaseSpec, cluster: ConfiguredCluster) -> dict[str, PlannedResource]:
    return (
        {
            PERMISSIONS_STEP_KEY: PlannedResource(
                cluster=cluster,
                resource_type=ClusterResourceKind.PERMISSIONS,
                name=spec.database.name,
                uid_step_key=DATABASE_STEP_KEY,
            )
        }
        if spec.users
        else {}
    )


def active_active_planned_resources(
    *, spec: DatabaseSpec, resource_naming: UserResourceNaming, clusters: list[ConfiguredCluster]
) -> dict[str, PlannedResource]:
    coordinator: ConfiguredCluster = coordinator_of(clusters=clusters)
    return {
        **planned_crdb(spec=spec, coordinator=coordinator),
        **planned_site_user_resources(spec=spec, resource_naming=resource_naming, clusters=clusters),
        **planned_crdb_permissions(spec=spec, coordinator=coordinator),
    }


def planned_crdb(*, spec: DatabaseSpec, coordinator: ConfiguredCluster) -> dict[str, PlannedResource]:
    return {
        CRDB_STEP_KEY: PlannedResource(
            cluster=coordinator,
            resource_type=ClusterResourceKind.CRDB,
            name=spec.database.name,
            uid_step_key=CRDB_STEP_KEY,
        )
    }


def planned_site_user_resources(
    *, spec: DatabaseSpec, resource_naming: UserResourceNaming, clusters: list[ConfiguredCluster]
) -> dict[str, PlannedResource]:
    return {
        resource.step_key: PlannedResource(
            cluster=cluster, resource_type=resource.kind, name=resource.name, uid_step_key=resource.step_key
        )
        for cluster in clusters
        for user in spec.users
        for resource in site_user_resources(
            resource_naming=resource_naming,
            database_name=spec.database.name,
            user_name=user.name,
            cluster_fqdn=cluster.fqdn,
        ).in_creation_order
    }


def planned_crdb_permissions(
    *, spec: DatabaseSpec, coordinator: ConfiguredCluster
) -> dict[str, PlannedResource]:
    if not spec.users:
        return {}
    return {
        PERMISSIONS_STEP_KEY: PlannedResource(
            cluster=coordinator,
            resource_type=ClusterResourceKind.PERMISSIONS,
            name=spec.database.name,
            uid_step_key=CRDB_STEP_KEY,
        )
    }
